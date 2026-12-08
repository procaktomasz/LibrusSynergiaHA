"""The Librus APIX integration."""

import asyncio
import logging
import re
import time
from datetime import date
from typing import Any, Dict, List, Optional

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, SupportsResponse
from homeassistant.const import CONF_USERNAME, CONF_PASSWORD
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.storage import Store
from homeassistant.loader import async_get_integration

from librus_apix.client import Client, Token, new_client
from librus_apix.exceptions import TokenError
from requests.cookies import RequestsCookieJar

# Moduly ladowane razem z integracja: HA importuje ja w executorze, a import
# wewnatrz funkcji async blokowalby petle zdarzen przy pierwszym uzyciu (start HA).
import bs4  # noqa: F401
import soupsieve  # noqa: F401
import librus_apix.announcements  # noqa: F401
import librus_apix.attendance  # noqa: F401
import librus_apix.completed_lessons  # noqa: F401
import librus_apix.grades  # noqa: F401
import librus_apix.homework  # noqa: F401
import librus_apix.messages  # noqa: F401
import librus_apix.schedule  # noqa: F401
import librus_apix.student_information  # noqa: F401
import librus_apix.timetable  # noqa: F401
from . import plan_lekcji  # noqa: F401
from . import terminarz  # noqa: F401

from .const import DOMAIN, is_exam_event
from .sensor import LibrusDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)


def _z_tracebackiem() -> bool:
    """Traceback w logu bledu tylko przy wlaczonym debugu.

    Gdy Librus nie odpowiada, kazda metoda loguje blad - pelne tracebacki
    w kazdym cyklu zasmiecalyby log. Do diagnozy wystarczy wlaczyc debug.
    """
    return _LOGGER.isEnabledFor(logging.DEBUG)


def _current_semester() -> int:
    """Zwroc numer biezacego semestru (1 lub 2) wg polskiego roku szkolnego.

    Semestr 1: wrzesien (9) - styczen (1)
    Semestr 2: luty (2) - czerwiec (6)
    Lipiec-sierpien to wakacje - zwracamy 2 (ostatni semestr roku).
    """
    m = date.today().month
    return 1 if m >= 9 else 2

def _iso_date(d: str) -> str:
    """Znormalizuj date do formatu RRRR-MM-DD (jesli sie da)."""
    from datetime import datetime

    d = (d or "").strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(d, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return d


def _rodzaj_zdarzenia(tytul: str, href: str) -> str:
    """Rozpoznaj rodzaj wpisu terminarza po tytule i adresie szczegolow.

    - szczegoly_wolne/...: "Nauczyciel: ..." to nieobecnosc nauczyciela,
      pozostale (np. "Swieto Niepodleglosci: SP") to dni wolne,
    - bez odnosnika: zastepstwa ("Zastepstwo ...", "X na lekcji nr: 6 (...)"),
      przesuniecia i odwolania,
    - szczegoly/...: kategoria wpisana przez nauczyciela (sprawdzian,
      kartkowka, ...), nieznane kategorie to "wydarzenie".
    """
    t = (tytul or "").strip().lower()
    h = href or ""
    if "szczegoly_wolne" in h:
        return "nieobecnosc_nauczyciela" if t.startswith("nauczyciel") else "dzien_wolny"
    if "przesunięcie" in t or "przesuniecie" in t:
        return "przesuniecie"
    if "odwołan" in t or "odwolan" in t:
        return "odwolanie"
    if "zastępstwo" in t or "zastepstwo" in t or " na lekcji nr" in t:
        return "zastepstwo"
    if any(x in t for x in ("sprawdzian", "klasówka", "klasowka", "praca klasowa", "test")):
        return "sprawdzian"
    if "kartkówka" in t or "kartkowka" in t:
        return "kartkowka"
    return "wydarzenie"


# Klucze opisu wpisu terminarza. Gdy biblioteka nie ma dla nich tresci, wpisuje
# "unknown" (domyslny tytul: "Nauczyciel: unknown<br />Opis: unknown").
_KLUCZE_SZCZEGOLOW = ("Data dodania", "Nauczyciel", "Przedmiot", "Kategoria", "Opis")


def _szczegoly_zdarzenia(data: dict | None) -> dict[str, str]:
    """Zbuduj slownik `szczegoly` wpisu terminarza z danych biblioteki.

    - znany klucz bez tresci ("unknown") jest pomijany, zamiast skleic go
      z nazwa kolejnego klucza ("unknown\nOpis"),
    - linia bez dwukropka w opisie (biblioteka daje jej "unknown") dopisuje sie
      do poprzedniej wartosci,
    - kolejne linie "klucz: wartosc" wewnatrz opisu dopisuja sie do `Opis`.
    """
    szczegoly: dict[str, str] = {}
    last_key = None
    for k, v in (data or {}).items():
        if k in _KLUCZE_SZCZEGOLOW and str(v).strip().lower() == "unknown":
            last_key = None
        elif v == "unknown" and last_key:
            szczegoly[last_key] += f"\n{k}"
        elif last_key == "Opis" and k not in _KLUCZE_SZCZEGOLOW:
            szczegoly[last_key] += f"\n{k}: {v}"
        else:
            szczegoly[k] = v
            last_key = k
    return szczegoly


_ZASTEPSTWO_PRZEDMIOT = re.compile(r"na lekcji nr:?\s*\d+\s*\((.+)\)\s*$", re.IGNORECASE)


def _przedmiot_zdarzenia(przedmiot: str | None, tytul: str | None) -> str:
    """Przedmiot wpisu terminarza.

    Zastepstwa nie maja osobnego przedmiotu (biblioteka powtarza tytul), wiec
    bierzemy nazwe z konca tytulu: "... na lekcji nr: 4 (wychowanie fizyczne)".
    Pozostale wpisy (np. dni wolne) zostaja bez zmian.
    """
    przedmiot = (przedmiot or "").strip()
    tytul = (tytul or "").strip()
    if przedmiot == tytul and (m := _ZASTEPSTWO_PRZEDMIOT.search(tytul)):
        return m.group(1).strip()
    return przedmiot


def nowy_klient() -> Client:
    """Nowy klient librus-apix z własnym tokenem i słoikiem ciasteczek.

    W librus-apix 1.5.3 Client ma domyślne argumenty extra_cookies=RequestsCookieJar()
    i token=Token(), tworzone raz przy imporcie, a new_client() nie przekazuje
    ciasteczek. Wszystkie konta (np. dwoje dzieci) dzielą więc jeden słoik, w tym
    oauth_token. Przy kilku kontach zapytania do gateway API (uwagi, frekwencja,
    zajęcia dodatkowe) szły z tokenem innego konta i zwracały dane innego dziecka.
    """
    client = new_client(token=Token())
    client.cookies = RequestsCookieJar()
    return client


def _get_oauth_token(client) -> str | None:
    """Bezpiecznie pobierz token OAuth bez wywoływania CookieConflictError."""
    token_obj = getattr(client, "token", None)
    if token_obj and getattr(token_obj, "oauth", None):
        return token_obj.oauth
    cookies = getattr(client, "cookies", None)
    if cookies and hasattr(cookies, "__iter__"):
        for c in cookies:
            if getattr(c, "name", None) == "oauth_token" and c.value:
                return c.value
    return None


def _set_oauth_cookie(jar, oauth_val: str) -> None:
    """Ustaw ciasteczko oauth_token z domeną synergia.librus.pl, usuwając duplikaty."""
    if jar is None or not hasattr(jar, "set"):
        return
    try:
        to_remove = [c for c in jar if getattr(c, "name", None) == "oauth_token"]
        for c in to_remove:
            jar.clear(c.domain, c.path, c.name)
    except Exception as clear_ex:
        _LOGGER.debug("Błąd czyszczenia zduplikowanych ciasteczek oauth_token: %s", clear_ex)
    try:
        jar.set("oauth_token", oauth_val, domain="synergia.librus.pl", path="/")
    except Exception as set_ex:
        _LOGGER.debug("Błąd ustawiania ciasteczka oauth_token: %s", set_ex)


# Odpowiedzi rodzica z folderu „Wysłane” – tylko do analizy AI.
# Celowo GET (nie librus_apix.messages.get_sent, który robi POST na adres używany
# też do wysyłania wiadomości) i tylko pierwsza strona listy, bez treści.
_PREFIKS_ODP = re.compile(r"^\s*((re|odp|fwd|fw|pd)\s*:\s*)+", re.IGNORECASE)


def _temat_bez_prefiksow(temat: str) -> str:
    t = _PREFIKS_ODP.sub("", temat or "")
    t = re.sub(r"\s+", " ", t).strip().rstrip(".").strip().lower()
    return t


def _pobierz_wyslane(client) -> list:
    from bs4 import BeautifulSoup
    from librus_apix.helpers import no_access_check
    from librus_apix.messages import parse_sent

    resp = client.get(client.SEND_MESSAGE_URL)
    return parse_sent(no_access_check(BeautifulSoup(resp.text, "lxml")))


def _oznacz_odpowiedziane(odebrane: list, wyslane: list) -> None:
    """Dopisz do odebranych pole 'odpowiedziano' (data pierwszej późniejszej odpowiedzi)."""
    tematy = [(_temat_bez_prefiksow(s.title), (s.date or "").strip()) for s in wyslane]
    for m in odebrane:
        t = _temat_bez_prefiksow(m.get("title", ""))
        data = (m.get("date") or "").strip()
        if len(t) < 5:
            continue
        pasujace = [
            d for st, d in tematy
            if d > data and len(st) >= 5 and (st == t or st.startswith(t) or t.startswith(st))
        ]
        if pasujace:
            m["odpowiedziano"] = min(pasujace)


def _ensure_oauth(client, force_refresh: bool = False) -> str | None:
    """Zapewnij token OAuth bez nadmiarowych zapytań ani konfliktów ciasteczek."""
    oauth = _get_oauth_token(client)
    if oauth and not force_refresh:
        _set_oauth_cookie(getattr(client, "cookies", None), oauth)
        return oauth
    try:
        oauth = client.refresh_oauth()
        if oauth:
            _set_oauth_cookie(getattr(client, "cookies", None), oauth)
        return oauth
    except Exception as ex:
        _LOGGER.debug("Błąd odświeżania tokena OAuth: %s", ex)
        return None


# Linia "Klucz: wartosc" w opisie oceny (Kategoria:, Data:, Nauczyciel: ...)
_KLUCZ_OPISU = re.compile(r"^[A-ZĄĆĘŁŃÓŚŹŻ][\w .()/-]{0,40}: ")


def _opis_oceny(desc: str) -> str:
    r"""Wyciagnij slowny opis oceny z pola desc biblioteki librus-apix.

    librus-apix sklada desc jako "Ocena: <symbol>\nPrzedmiot: <przedmiot>\n"
    + tresc atrybutu title. Przy ocenach tekstowych/symbolicznych (np. "T",
    "np") w title jest dodatkowa linia "Ocena: <opis>", czasem wielowierszowa,
    np. "Ocena: Diagnoza\n\n12/20p\n\n60%". Zwraca opis (linie laczone " · ")
    albo "" gdy go nie ma.
    """
    lines = (desc or "").split("\n")[2:]  # pomijamy linie dodane przez biblioteke
    opis = []
    for i, line in enumerate(lines):
        if line.startswith("Ocena: "):
            opis.append(line[len("Ocena: "):].strip())
            for nxt in lines[i + 1:]:
                if _KLUCZ_OPISU.match(nxt):
                    break
                if nxt.strip():
                    opis.append(nxt.strip())
            break
    return " · ".join(x for x in opis if x)


def _oceny_poprawione(soup) -> set:
    """Odnosniki ocen poprawionych ze strony ocen Librusa.

    Librus pokazuje poprawe jako grupe w nawiasie: [ocena pierwotna, poprawa].
    Ostatnia ocena w nawiasie jest aktualna, wczesniejsze zostaly poprawione
    i nie licza sie do sredniej - takze z flaga "Licz do sredniej: tak".
    """
    poprawione = set()
    for grupa in soup.find_all("span"):
        oceny = grupa.find_all("span", class_="grade-box", recursive=False)
        if len(oceny) < 2 or "[" not in grupa.get_text():
            continue
        for box in oceny[:-1]:
            a = box.find("a")
            href = a.attrs.get("href", "") if a is not None else ""
            if href:
                poprawione.add(href)
    return poprawione


def _srednie_z_librusa(srednie, semestr: int) -> Dict[str, float]:
    """Srednie przedmiotow z tabeli ocen Librusa dla danego semestru (#65).

    `srednie` to slownik przedmiot -> lista Gpa z biblioteki. Gdy szkola nie
    pokazuje srednich, Librus ma tam "-" (albo nic) - takich nie zwracamy,
    wtedy czujniki licza srednia same.
    """
    wynik: Dict[str, float] = {}
    for przedmiot, lista in (srednie or {}).items():
        for gpa in lista or []:
            if getattr(gpa, "semester", None) != semestr:
                continue
            try:
                wartosc = float(str(getattr(gpa, "gpa", "")).replace(",", ".").strip())
            except (TypeError, ValueError):
                continue
            if 1.0 <= wartosc <= 6.0:
                wynik[przedmiot] = round(wartosc, 2)
    return wynik


def _rozdziel_nauczyciela_i_sale(tekst: str) -> tuple[str, str]:
    """Nauczyciel i sala z tekstu planu ("Kowalski Jan s. 12", "Kowalski Jan - 5").

    Sala jest oddzielana tylko po " s. ", " sala " albo " - " (ze spacjami),
    więc nazwisko z łącznikiem ("Węgrzyn-Woźniak") zostaje w całości (#62).
    """
    tekst = (tekst or "").strip()
    t_low = tekst.lower()
    for sep in (" s. ", " sala "):
        if sep in t_low:
            idx = t_low.rfind(sep)
            return tekst[:idx].strip(), tekst[idx + 1:].strip()
    if " - " in tekst:
        nauczyciel, sala = tekst.rsplit(" - ", 1)
        return nauczyciel.strip(), sala.strip()
    return tekst, ""


def _numer_sali(sala: str) -> str:
    """Sala bez przedrostka "s." / "sala" - do porównania z opisem zmiany."""
    return re.sub(r"^(s\.|sala)\s*", "", sala or "", flags=re.IGNORECASE).strip()


def _flaga_sredniej(desc: str) -> str:
    """Wartosc "Licz do sredniej" z opisu oceny: "tak", "nie" albo "" (brak informacji).

    Bez granicy slowa: przy tytulach z <br/> biblioteka skleja linie
    ("Licz do sredniej: takWaga: 1").
    """
    m = re.search(r"Licz do średniej:\s*(tak|nie)", desc or "", re.IGNORECASE)
    return m.group(1).lower() if m else ""


def _liczona_z_opisu(desc: str) -> bool:
    """Czy ocena liczy sie do sredniej.

    False tylko przy jawnym "Licz do sredniej: nie" w opisie - biblioteka zwraca
    counts=False takze wtedy, gdy tej informacji w opisie w ogole nie ma.
    """
    return _flaga_sredniej(desc) != "nie"


def _poprawa_z_opisu(desc: str) -> str:
    """Ktora ocene poprawia ta ocena, np. "2 (Poprawa)" ("" gdy to nie poprawa)."""
    m = re.search(r"^Poprawa oceny:\s*(.+)$", desc or "", re.MULTILINE)
    return m.group(1).strip() if m else ""


def _parse_point_grades(html) -> list:
    """Odczytaj oceny z sekcji "Oceny punktowe" strony ocen.

    librus_apix.grades.get_grades pomija te wiersze (maja mniej kolumn niz
    tabela zwyklych ocen). Wiersz przedmiotu rozpoznajemy po obrazku
    z id "przedmioty_OP_<id>"; komorki (bez pierwszej): przedmiot,
    oceny I okresu, wynik I, oceny II okresu, wynik II, wynik roczny.
    Opis oceny jest w atrybucie title odnosnika, np.
    "Kategoria: Aktywnosc (0-100)<br>Data: 2026-09-21 (pon.)<br>...".
    """
    import html as html_lib
    import re

    from bs4 import BeautifulSoup

    # html moze byc juz sparsowanym BeautifulSoup (jedno parsowanie strony ocen)
    soup = BeautifulSoup(html, "lxml") if isinstance(html, (str, bytes)) else html
    result = []
    for img in soup.select('img[id^="przedmioty_OP_"]'):
        row = img.find_parent("tr")
        if row is None or row.get("id"):
            continue  # wiersz ze szczegolami (ukryty) ma id - pomijamy
        cells = [td for td in row.find_all("td", recursive=False) if "screen-only" not in (td.get("class") or [])]
        if len(cells) < 2:
            continue
        subject = cells[0].get_text(" ", strip=True)
        for semester, idx in ((1, 1), (2, 3)):
            if idx >= len(cells):
                continue
            for a in cells[idx].select("span.grade-box > a"):
                title = html_lib.unescape(a.get("title", ""))
                attrs = {}
                for part in re.split(r"<br\s*/?>", title):
                    if ": " in part:
                        key, value = part.split(": ", 1)
                        attrs[key.strip()] = value.strip()
                category = attrs.get("Kategoria", "")
                max_points = None
                m = re.search(r"\(\s*(\d+)\s*-\s*(\d+)\s*\)\s*$", category)
                if m:
                    max_points = int(m.group(2))
                    category = category[: m.start()].strip()
                value = a.get_text(strip=True)
                percent = None
                try:
                    if max_points:
                        percent = round(float(value.replace(",", ".")) * 100 / max_points, 1)
                except ValueError:
                    pass
                result.append({
                    "subject": subject,
                    "grade": value,
                    "date": _iso_date(attrs.get("Data", "")[:10]),
                    "category": category,
                    "teacher": attrs.get("Nauczyciel", ""),
                    "semester": semester,
                    "komentarz": attrs.get("Komentarz", ""),
                    "type": "points",
                    "max_points": max_points,
                    "percent": percent,
                    "counts": attrs.get("Licz do wyniku", "").upper() == "TAK",
                    # Niewliczana tylko przy jawnym "NIE"
                    "liczona": attrs.get("Licz do wyniku", "").strip().upper() != "NIE",
                    "flaga_sredniej": {"TAK": "tak", "NIE": "nie"}.get(attrs.get("Licz do wyniku", "").strip().upper(), ""),
                    "waga": None,
                    "poprawa_oceny": "",
                })
    return result


def _dolacz_oceny_opisowe_z_api(client, soup, desc_grades: list) -> None:
    """Dolacz oceny opisowe z nowego schematu Librusa (#50).

    W nowym schemacie strona zawiera pusta tabele, a oceny doczytuje JavaScript
    z API. librus-apix >= 1.6.0 robi to w get_grades(), ale integracja wola
    funkcje biblioteki bezposrednio (oceny punktowe i zachowanie z tej samej
    strony), wiec powtarzamy ten krok. Jak w bibliotece: API uzupelnia tylko
    przedmioty bez ocen opisowych z HTML. Wywolywane w executorze.
    """
    import librus_apix.grades as gr

    pobierz = getattr(gr, "_extract_grades_descriptive_from_api", None)
    if pobierz is None:
        _LOGGER.warning(
            "Szkoła używa nowego schematu ocen opisowych - do ich pobrania potrzebna jest biblioteka librus-apix >= 1.6.0"
        )
        return
    try:
        z_api = pobierz(client, soup.select("table.newSchemaGradesByStudentTable tr.studentRow"))
    except Exception as ex:
        _LOGGER.warning("Nie udało się pobrać ocen opisowych (nowy schemat Librusa): %s", ex, exc_info=_z_tracebackiem())
        return
    for i, semestr in enumerate(z_api[: len(desc_grades)]):
        for przedmiot, oceny in semestr.items():
            if not desc_grades[i][przedmiot]:
                desc_grades[i][przedmiot] = oceny


def _klucz_oceny(g: dict) -> tuple:
    """Przedmiot, data i wartosc oceny - do wykrycia tej samej oceny z dwoch zrodel."""
    return (
        (g.get("subject") or "").strip().lower(),
        _iso_date(str(g.get("date") or "")[:10]),
        str(g.get("grade") or "").strip(),
    )


def _parse_behavior_grades(html) -> Optional[dict]:
    """Odczytaj oceny i punkty zachowania ze strony ocen.

    Wyszukuje wiersz "Zachowanie" (np. znacznik z id 'przedmioty_zachowanie_node')
    oraz powiązaną podtabelę '#przedmioty_zachowanie'.
    Zwraca słownik z punktami startowymi, sumami per okres, przewidywanymi ocenami
    oraz listą poszczególnych wpisów punktowych.
    """
    import html as html_lib
    import re
    from bs4 import BeautifulSoup

    # html moze byc juz sparsowanym BeautifulSoup (jedno parsowanie strony ocen)
    soup = BeautifulSoup(html, "lxml") if isinstance(html, (str, bytes)) else html

    node = soup.select_one('#przedmioty_zachowanie_node')
    sub_table = soup.select_one('#przedmioty_zachowanie')

    main_row = None
    if node:
        main_row = node.find_parent("tr")
    else:
        for tr in soup.find_all("tr"):
            for td in tr.find_all("td"):
                if td.get_text(strip=True).lower() == "zachowanie":
                    main_row = tr
                    break
            if main_row:
                break

    if not main_row and not sub_table:
        return None

    result = {
        "punkty_startowe": None,
        "suma_okres_1": None,
        "suma_okres_2": None,
        "ocena_przewidywana_okres_1": "",
        "ocena_przewidywana_okres_2": "",
        "ocena_srodroczna": "",
        "ocena_roczna": "",
        "wpisy": [],
    }

    # 1. Odczyt z podtabeli szczegółowej, jeśli istnieje
    if sub_table:
        current_period = 1
        for tr in sub_table.find_all("tr"):
            tr_text = tr.get_text(" ", strip=True)
            if "Okres 1" in tr_text:
                current_period = 1
                continue
            elif "Okres 2" in tr_text:
                current_period = 2
                continue

            if "Punkty startowe" in tr_text:
                for td in tr.find_all("td"):
                    val = td.get_text(strip=True)
                    if val.replace(".", "", 1).replace("-", "", 1).isdigit():
                        pts = float(val) if "." in val else int(val)
                        result["punkty_startowe"] = pts
                        break
            elif "Suma" in tr_text:
                for td in tr.find_all("td"):
                    val = td.get_text(strip=True)
                    if val.replace(".", "", 1).replace("-", "", 1).isdigit():
                        pts = float(val) if "." in val else int(val)
                        if current_period == 1:
                            result["suma_okres_1"] = pts
                        else:
                            result["suma_okres_2"] = pts
                        break
            elif "Ocena śródroczna przewidywana" in tr_text:
                parts = tr_text.split(":", 1)
                if len(parts) > 1:
                    val = parts[1].strip()
                    if val and val != "-":
                        result["ocena_przewidywana_okres_1"] = val
            elif "Ocena roczna przewidywana" in tr_text:
                parts = tr_text.split(":", 1)
                if len(parts) > 1:
                    val = parts[1].strip()
                    if val and val != "-":
                        result["ocena_przewidywana_okres_2"] = val

    # 2. Odczyt ze znaczków ocen w wierszu głównym
    if main_row:
        cells = [td for td in main_row.find_all("td", recursive=False) if "screen-only" not in (td.get("class") or [])]

        if len(cells) > 2:
            val = cells[2].get_text(strip=True)
            if val and val != "-":
                result["ocena_srodroczna"] = val
        if len(cells) > 4:
            val = cells[4].get_text(strip=True)
            if val and val != "-":
                result["ocena_roczna"] = val

        period_mapping = [(1, 1), (2, 3)]
        for period, col_idx in period_mapping:
            if col_idx >= len(cells):
                continue
            td = cells[col_idx]

            if result["punkty_startowe"] is None:
                start_span = td.select_one('span.tooltip[title*="Punkty startowe"], span[title*="Punkty startowe"]')
                if start_span:
                    st_val = start_span.get_text(strip=True)
                    if st_val.isdigit():
                        result["punkty_startowe"] = int(st_val)

            for a in td.select("span.grade-box > a"):
                title = html_lib.unescape(a.get("title", ""))
                val_text = a.get_text(strip=True)

                parent_box = a.find_parent("span", class_="grade-box")
                box_class = parent_box.get("class", []) if parent_box else []
                is_negative = "negative-behaviour" in box_class or val_text.startswith("-")
                typ = "negatywny" if is_negative else "pozytywny"

                kategoria = ""
                data_wyst = ""
                nauczyciel = ""
                komentarz = ""

                parts = re.split(r"<br\s*/?>", title)
                if parts:
                    first_line = parts[0].strip()
                    m = re.match(r"^(.*?)(?:\((?:[-+]?\d+)\))?$", first_line)
                    kategoria = m.group(1).strip() if m else first_line

                for part in parts[1:]:
                    part_str = part.strip()
                    if part_str.startswith("Data wystawienia:"):
                        data_wyst = part_str.split(":", 1)[1].strip()
                    elif part_str.startswith("Dodał:"):
                        nauczyciel = part_str.split(":", 1)[1].strip()
                    elif part_str.startswith("Komentarz:"):
                        komentarz = part_str.split(":", 1)[1].strip()

                punkty = None
                try:
                    punkty = float(val_text.replace(",", ".")) if "." in val_text or "," in val_text else int(val_text)
                except ValueError:
                    pass

                result["wpisy"].append({
                    "kategoria": kategoria,
                    "punkty": punkty,
                    "typ": typ,
                    "data": data_wyst,
                    "nauczyciel": nauczyciel,
                    "komentarz": komentarz,
                    "okres": period,
                })

    result["wpisy"].sort(key=lambda x: x.get("data") or "", reverse=True)
    return result


def _parse_completed_lessons(html: str) -> list:
    """Sparsuj tabele strony "Zrealizowane lekcje".

    Kolumny: Data | Dzien | Nr lekcji | Przedmiot, nauczyciel | Temat | Z |
    [e-Tablica] | Frekwencja. Liczba kolumn rozni sie miedzy szkolami, wiec
    frekwencje bierzemy z odnosnika w ramce (p.box > a) albo z ostatniej
    kolumny. Zastepstwo Librus oznacza nazwiskiem zastepcy w nawiasie
    kwadratowym: "Kowalska Anna [Nowak Maria]".
    """
    import re
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "lxml")
    lessons = []
    for tr in soup.select('table[class="decorated"] > tbody > tr'):
        data_td = tr.select_one("td.center.small")
        dzien_td = tr.select_one("td.tiny")
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td", attrs={"class": None})]
        if len(cells) < 3:
            continue

        try:
            numer = int(cells[0])
        except ValueError:
            numer = None

        parts = re.split(r"\s*,\s*", cells[1], maxsplit=1)
        przedmiot = parts[0].strip()
        nauczyciel = parts[1].strip() if len(parts) > 1 else ""
        zastepca = ""
        m = re.match(r"^(.*?)\s*\[(.+)\]\s*$", nauczyciel)
        if m:
            nauczyciel, zastepca = m.group(1).strip(), m.group(2).strip()

        obecnosc = ""
        obecnosc_opis = ""
        box = tr.select_one("p.box a")
        if box is not None:
            obecnosc = box.get_text(strip=True)
            m = re.search(r"Rodzaj:\s*([^<]+)", box.get("title", ""))
            if m:
                obecnosc_opis = m.group(1).strip()
        elif len(cells) >= 4:
            obecnosc = cells[-1]

        lessons.append({
            "data": _iso_date(data_td.get_text(strip=True) if data_td else ""),
            "dzien_tygodnia": dzien_td.get_text(strip=True) if dzien_td else "",
            "numer": numer,
            "przedmiot": przedmiot,
            "nauczyciel": nauczyciel,
            "zastepca": zastepca,
            "zastepstwo": bool(zastepca),
            "temat": cells[2],
            "obecnosc": obecnosc,
            "obecnosc_opis": obecnosc_opis,
        })
    return lessons


PLATFORMS = ["sensor", "calendar", "todo", "button", "binary_sensor"]

CONFIG_SCHEMA = vol.Schema(
    {
        DOMAIN: vol.Schema(
            {
                vol.Required(CONF_USERNAME): cv.string,
                vol.Required(CONF_PASSWORD): cv.string,
            }
        )
    },
    extra=vol.ALLOW_EXTRA,
)


class LibrusApiClient:
    """Class to interface with the Librus API."""

    # Blokada ponownego logowania po bledzie (sekundy): 5 min, 10, 20 ... max 2 h.
    # Chroni konto przed seria nieudanych logowan (np. po zmianie hasla).
    AUTH_BACKOFF_START = 300
    AUTH_BACKOFF_MAX = 7200
    # TokenError na sesji mlodszej niz to (s) oznacza brak dostepu do modulu
    SWIEZA_SESJA = 60
    BRAK_DOSTEPU_BLOKADA = 24 * 3600
    # Srednie przedmiotow z Librusa z ostatniego pobrania ocen (#65)
    _srednie_librus: Dict[str, float] = {}

    def __init__(self, username: str, password: str, options: dict = None, hass: HomeAssistant = None):
        """Initialize the client."""
        self.username = username
        self.password = password
        self.options = options or {}
        self.hass = hass
        self._client: Client = None
        self._token = None
        self._auth_lock = asyncio.Lock()
        self._session_lock = asyncio.Lock()
        self._pending_message_hrefs = []
        self._message_cache = {}
        self._store = Store(hass, 1, f"{DOMAIN}_messages_cache_{self.username}") if hass else None
        self._bg_fetch_task = None
        self.coordinator = None
        self._behavior_data = None
        self._grades_attempted = False
        self._auth_failures = 0
        self._auth_blocked_until = 0.0
        # Czas ostatniego udanego logowania i moduly bez dostepu (#48)
        self._auth_time = 0.0
        self._brak_dostepu: Dict[str, float] = {}
        self._brak_dostepu_zgloszone: set = set()
        # Slowniki API dla zadan od nauczycieli (przedmioty, kategorie, osoby)
        self._slowniki: Dict[str, Dict] = {}

    def _modul_niedostepny(self, modul: str) -> bool:
        """Czy modul jest pomijany po wczesniejszym "Brak dostepu" w Librusie."""
        do_kiedy = self._brak_dostepu.get(modul)
        if do_kiedy is None:
            return False
        if time.monotonic() < do_kiedy:
            return True
        self._brak_dostepu.pop(modul, None)
        return False

    def _obsluz_brak_dostepu(self, modul: str) -> bool:
        """Rozpoznaj brak dostepu do modulu zamiast wygaslej sesji.

        Librus dla modulow niedostepnych na koncie (np. konto przedszkolne) zwraca
        strone "Brak dostepu", a librus-apix zglasza wtedy TokenError - tak samo
        jak przy wygaslej sesji. Jesli sesja jest swieza, ponowne logowanie nic
        nie da: oznaczamy modul jako niedostepny i pomijamy go przez dobe.
        Zwraca True, gdy modul oznaczono (bez ponownego logowania).
        """
        if time.monotonic() - self._auth_time > self.SWIEZA_SESJA:
            return False
        self._brak_dostepu[modul] = time.monotonic() + self.BRAK_DOSTEPU_BLOKADA
        if modul not in self._brak_dostepu_zgloszone:
            self._brak_dostepu_zgloszone.add(modul)
            _LOGGER.warning(
                "Konto %s nie ma dostępu do modułu '%s' (Librus: Brak dostępu) - pomijam go przez %d h",
                self.username, modul, self.BRAK_DOSTEPU_BLOKADA // 3600,
            )
        else:
            _LOGGER.debug("Nadal brak dostępu do modułu '%s' dla %s", modul, self.username)
        return True

    async def async_init_cache(self) -> None:
        """Load cached message contents from persistent store."""
        if self._store:
            try:
                cached = await self._store.async_load()
                if isinstance(cached, dict):
                    self._message_cache.update(cached)
                    _LOGGER.debug("Zaladowano %d wiadomosci z trwalego cache dla %s", len(self._message_cache), self.username)
            except Exception as ex:
                _LOGGER.warning("Nie udalo sie wczytac cache wiadomosci dla %s: %s", self.username, ex)

    async def async_save_cache(self) -> None:
        """Save cached message contents to persistent store."""
        if self._store:
            try:
                if len(self._message_cache) > 100:
                    keys = list(self._message_cache.keys())
                    for k in keys[:-100]:
                        self._message_cache.pop(k, None)
                await self._store.async_save(self._message_cache)
            except Exception as ex:
                _LOGGER.warning("Nie udalo sie zapisac cache wiadomosci dla %s: %s", self.username, ex)

    def _start_background_message_fetcher(self, hrefs: list) -> None:
        """Start background task to gently fetch message contents one by one."""
        if not self.hass:
            return

        if not hasattr(self, "_pending_message_hrefs"):
            self._pending_message_hrefs = []
        for h in hrefs:
            if h not in self._pending_message_hrefs and h not in self._message_cache:
                self._pending_message_hrefs.append(h)

        if self._bg_fetch_task and not self._bg_fetch_task.done():
            return

        async def _fetcher():
            from librus_apix.messages import message_content
            from contextlib import nullcontext
            loop = asyncio.get_running_loop()
            updated_any = False

            while self._pending_message_hrefs:
                href = self._pending_message_hrefs.pop(0)
                if href in self._message_cache:
                    continue

                lock = getattr(self, "_session_lock", None) or nullcontext()
                success = False
                try:
                    async with lock:
                        if not self._client or not self._token:
                            if not await self.async_authenticate():
                                _LOGGER.debug("Brak uwierzytelnienia dla zadania w tle, przerywam kolejkę")
                                self._pending_message_hrefs.insert(0, href)
                                break
                        msg_data = await loop.run_in_executor(None, message_content, self._client, href)
                        content_str = msg_data.content if hasattr(msg_data, 'content') else str(msg_data)
                        formatted_content = content_str.replace("\n", "<br>") if isinstance(content_str, str) else content_str
                        self._message_cache[href] = formatted_content
                        updated_any = True
                        success = True
                        _LOGGER.debug("Pobrano tresc wiadomosci w tle dla %s", href)
                except Exception as ex:
                    _LOGGER.debug("Blad pobierania tresci wiadomosci %s w tle: %s", href, ex)

                # Odstęp czasowy POZA blokadą sesji, aby nie blokować innych zadań ani koordynatora
                await asyncio.sleep(1.5 if success else 1.0)

            if updated_any:
                await self.async_save_cache()
                if self.coordinator and self.coordinator.data:
                    msgs = self.coordinator.data.get("wiadomosci", [])
                    for m in msgs:
                        h = m.get("href")
                        if h in self._message_cache:
                            m["content"] = self._message_cache[h]
                    self.coordinator.async_update_listeners()

        self._bg_fetch_task = self.hass.async_create_task(_fetcher())

    def _reset_auth(self) -> None:
        """Reset authentication state to force re-authentication on next call."""
        orig_close = getattr(self, "_orig_session_close", None)
        if orig_close and self._client and hasattr(self._client, "_session"):
            try:
                orig_close()
            except Exception:
                pass
        self._orig_session_close = None
        self._client = None
        self._token = None

    async def async_authenticate(self):
        """Authenticate with Librus API."""
        async with self._auth_lock:
            now = time.monotonic()
            if now < self._auth_blocked_until:
                _LOGGER.debug(
                    "Pomijam logowanie %s po wcześniejszym błędzie (ponowna próba za %d s)",
                    self.username, int(self._auth_blocked_until - now),
                )
                return False
            try:
                loop = asyncio.get_running_loop()
                self._client = await loop.run_in_executor(None, nowy_klient)
                if hasattr(self._client, "_session") and hasattr(self._client._session, "request"):
                    _orig_request = self._client._session.request
                    def _request_with_timeout(*args, **kwargs):
                        kwargs.setdefault("timeout", 15)
                        return _orig_request(*args, **kwargs)
                    self._client._session.request = _request_with_timeout

                    # Keep-Alive: zapobieganie zamykaniu puli połączeń TCP/TLS przez 'with self._session as s:'
                    if hasattr(self._client._session, "close") and not getattr(self, "_orig_session_close", None):
                        self._orig_session_close = self._client._session.close
                        self._client._session.close = lambda: None

                self._token = await loop.run_in_executor(
                    None, self._client.get_token, self.username, self.password
                )
                _LOGGER.debug("Authentication successful for %s", self.username)
                self._auth_time = time.monotonic()
                self._auth_failures = 0
                self._auth_blocked_until = 0.0
                return True
            except Exception as ex:
                self._auth_failures += 1
                blokada = min(
                    self.AUTH_BACKOFF_START * 2 ** (self._auth_failures - 1),
                    self.AUTH_BACKOFF_MAX,
                )
                self._auth_blocked_until = time.monotonic() + blokada
                _LOGGER.error(
                    "Authentication failed (%d z rzędu, kolejna próba najwcześniej za %d min): %s",
                    self._auth_failures, blokada // 60, ex, exc_info=_z_tracebackiem(),
                )
                self._reset_auth()
                return False

    async def async_get_grades(self):
        """Get grades from Librus."""
        self._grades_attempted = True
        if self._modul_niedostepny("oceny"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None
                client = self._client

                def _fetch_grades_data():
                    html = client.post(
                        client.GRADES_URL, data={"zmiany_logowanie_wszystkie": "1"}
                    ).text
                    from bs4 import BeautifulSoup
                    from librus_apix.grades import (
                        no_access_check,
                        _extract_grades_numeric,
                        _extract_grades_descriptive,
                        ParseError,
                    )
                    soup = no_access_check(BeautifulSoup(html, "lxml"))
                    tr = soup.find_all("tr", attrs={"class": ["line0", "line1"], "id": None})
                    if len(tr) < 1:
                        raise ParseError("Error in parsing grades")
                    num_grades, avg_grades = _extract_grades_numeric(tr)
                    desc_grades = _extract_grades_descriptive(tr)
                    if soup.select_one("table.newSchemaGradesByStudentTable") is not None:
                        _dolacz_oceny_opisowe_z_api(client, soup, desc_grades)
                    # Ten sam soup dla ocen punktowych i zachowania - strona
                    # ocen jest najwieksza, parsujemy ja tylko raz.
                    try:
                        point_grades = _parse_point_grades(soup)
                    except Exception as pt_ex:
                        _LOGGER.debug("Nie udało się odczytać ocen punktowych: %s", pt_ex)
                        point_grades = []
                    try:
                        behavior_data = _parse_behavior_grades(soup)
                    except Exception as beh_ex:
                        _LOGGER.debug("Nie udało się odczytać zachowania: %s", beh_ex)
                        behavior_data = None
                    try:
                        poprawione = _oceny_poprawione(soup)
                    except Exception as pop_ex:
                        _LOGGER.debug("Nie udało się odczytać ocen poprawionych: %s", pop_ex)
                        poprawione = set()
                    return num_grades, avg_grades, desc_grades, point_grades, behavior_data, poprawione

                loop = asyncio.get_running_loop()
                numeric_grades, average_grades, descriptive_grades, point_grades, behavior_data, poprawione = await loop.run_in_executor(
                    None, _fetch_grades_data
                )
                self._behavior_data = behavior_data

                current_sem = _current_semester()
                _LOGGER.debug("Filtrowanie ocen dla semestru %d", current_sem)

                # Process all grades
                all_grades = []

                # Process numeric grades (only current semester)
                for subject_grades in numeric_grades:
                    for subject, grades_list in subject_grades.items():
                        for grade in grades_list:
                            if grade.semester != current_sem:
                                continue
                            
                            # Extract comment if available (as string)
                            komentarz_str = ""
                            comments_obj = getattr(grade, 'comments', None)
                            if comments_obj:
                                if isinstance(comments_obj, list):
                                    komentarz_str = " | ".join(c.text for c in comments_obj if hasattr(c, 'text'))
                                elif hasattr(comments_obj, 'text'):
                                    komentarz_str = comments_obj.text
                                else:
                                    komentarz_str = str(comments_obj)
                            
                            if not komentarz_str:
                                desc_text = getattr(grade, 'desc', '') or ''
                                for line in desc_text.splitlines():
                                    if line.startswith("Komentarz:"):
                                        komentarz_str = line.split(":", 1)[1].strip()
                                        break
                                    
                            all_grades.append({
                                'subject': subject,
                                'grade': grade.grade,
                                'date': grade.date,
                                'category': grade.category,
                                'teacher': getattr(grade, 'teacher', ''),
                                'semester': grade.semester,
                                'komentarz': komentarz_str,
                                'opis': _opis_oceny(getattr(grade, 'desc', '')),
                                'type': 'numeric',
                                'liczona': _liczona_z_opisu(getattr(grade, 'desc', '')),
                                'flaga_sredniej': _flaga_sredniej(getattr(grade, 'desc', '')),
                                'waga': getattr(grade, 'weight', None),
                                'poprawa_oceny': _poprawa_z_opisu(getattr(grade, 'desc', '')),
                                # Ocena pierwotna z nawiasu [ocena, poprawa] - nie liczy sie
                                'poprawiona': bool(getattr(grade, 'href', '')) and grade.href in poprawione,
                            })

                # Process descriptive grades (only current semester, many are actually numeric)
                for subject_grades in descriptive_grades:
                    for subject, grades_list in subject_grades.items():
                        for desc_grade in grades_list:
                            if desc_grade.semester != current_sem:
                                continue
                            grade_val = desc_grade.grade.strip()
                            
                            is_valid = False
                            if grade_val:
                                clean_val = grade_val.replace('+', '').replace('-', '')
                                if clean_val.isdigit():
                                    is_valid = True
                                elif clean_val.upper() in ['A', 'B', 'C', 'D', 'E', 'F']:
                                    is_valid = True
                                else:
                                    import re
                                    if re.search(r'^(\d+)(?:\s*(?:%|p|pkt))?$', grade_val.lower()):
                                        is_valid = True
                                        
                            if is_valid:
                                
                                desc_text = getattr(desc_grade, 'desc', '')
                                parsed_cat = ""
                                parsed_skill = ""
                                parsed_area = ""
                                parsed_content = ""
                                parsed_teacher = getattr(desc_grade, 'teacher', '')
                                parsed_comment = ""

                                for line in desc_text.split('\n'):
                                    if line.startswith("Kategoria:"):
                                        parsed_cat = line.split(":", 1)[1].strip()
                                    elif line.startswith("Umiejętność:"):
                                        parsed_skill = line.split(":", 1)[1].strip()
                                    elif line.startswith("Obszar:"):
                                        # Nowy schemat ocen opisowych (obszar oceniania)
                                        parsed_area = line.split(":", 1)[1].strip()
                                    elif line.startswith("Treść oceny:"):
                                        parsed_content = line.split(":", 1)[1].strip()
                                    elif not parsed_teacher and line.startswith("Nauczyciel:"):
                                        parsed_teacher = line.split(":", 1)[1].strip()
                                    elif line.startswith("Komentarz:"):
                                        parsed_comment = line.split(":", 1)[1].strip()
                                
                                final_cat = parsed_cat or parsed_area
                                if not final_cat and parsed_skill:
                                    final_cat = parsed_skill
                                elif not final_cat:
                                    final_cat = desc_text.split('\n')[0] if desc_text else ''

                                all_grades.append({
                                    'subject': subject,
                                    'grade': desc_grade.grade,
                                    'date': desc_grade.date,
                                    'category': final_cat,
                                    'teacher': parsed_teacher,
                                    'semester': desc_grade.semester,
                                    'komentarz': parsed_comment,
                                    'opis': _opis_oceny(desc_text) or parsed_content,
                                    'type': 'descriptive',
                                    'liczona': _liczona_z_opisu(desc_text),
                                    'flaga_sredniej': _flaga_sredniej(desc_text),
                                    'waga': getattr(desc_grade, 'weight', None),
                                    'poprawa_oceny': _poprawa_z_opisu(desc_text),
                                    'poprawiona': bool(getattr(desc_grade, 'href', '')) and desc_grade.href in poprawione,
                                })

                # Oceny punktowe pobrane z tego samego żądania. Biblioteka potrafi
                # zwrócić te same oceny z kategorią "kartkówka (0-100)" (#49) - wtedy
                # zostaje wersja punktowa (skala, procent do średniej), a wpis
                # z biblioteki jest zastępowany, po jednym na każdą ocenę punktową.
                z_biblioteki: Dict[tuple, List[int]] = {}
                for i, g in enumerate(all_grades):
                    z_biblioteki.setdefault(_klucz_oceny(g), []).append(i)
                for g in point_grades:
                    if g.get("semester") != current_sem:
                        continue
                    indeksy = z_biblioteki.get(_klucz_oceny(g))
                    if indeksy:
                        _LOGGER.debug("Ocena punktowa zastępuje tę samą ocenę z biblioteki: %s", _klucz_oceny(g))
                        all_grades[indeksy.pop(0)] = g
                        continue
                    all_grades.append(g)

                try:
                    self._srednie_librus = _srednie_z_librusa(average_grades, current_sem)
                except Exception as avg_ex:
                    _LOGGER.debug("Nie udało się odczytać średnich z Librusa: %s", avg_ex)
                    self._srednie_librus = {}

                return all_grades

            except TokenError as ex:
                if self._obsluz_brak_dostepu("oceny"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching grades (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get grades after re-authentication.")
                    return None
            except Exception as ex:
                if type(ex).__name__ == "ParseError":
                    _LOGGER.debug("Brak lub błąd parsowania ocen (np. konto bez dostępu do ocen): %s", ex)
                    return []
                _LOGGER.error(
                    "Failed to get grades: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_behavior(self) -> Optional[dict]:
        """Pobierz dane ocen i punktów z zachowania ze strony ocen.

        Zachowanie jest na tej samej stronie co oceny. Jeśli oceny były już
        pobierane (także nieudanie), nie wysyłamy drugiego zapytania.
        """
        if self._behavior_data is not None or self._grades_attempted:
            return self._behavior_data
        await self.async_get_grades()
        return self._behavior_data

    async def async_get_messages(self, count: int = 10):
        """Get latest messages from Librus (subject and sender only, no content fetch to avoid marking as read)."""
        if self._modul_niedostepny("wiadomosci"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None
                client = self._client

                from librus_apix.messages import get_received, message_content

                loop = asyncio.get_running_loop()
                messages = []
                seen = set()
                page = 0
                # Librus dla numeru strony poza zakresem zwraca ponownie ostatnią stronę,
                # więc kończymy, gdy strona nie wnosi nic nowego (bezpiecznik: 10 stron).
                while len(messages) < count and page < 10:
                    page_msgs = await loop.run_in_executor(None, get_received, client, page)
                    new_msgs = [m for m in page_msgs or [] if m.href not in seen]
                    if not new_msgs:
                        break
                    seen.update(m.href for m in new_msgs)
                    messages.extend(new_msgs)
                    page += 1
                messages = messages[:count] if messages else []
                
                fetch_content = self.options.get("fetch_messages_content", False)

                result = []
                missing_content_hrefs = []
                for msg in messages:
                    msg_dict = {
                        "author": msg.author,
                        "title": msg.title,
                        "date": msg.date,
                        "href": msg.href,
                        "unread": msg.unread,
                        "has_attachment": msg.has_attachment,
                    }
                    if fetch_content or not msg.unread:
                        if msg.href in self._message_cache:
                            msg_dict["content"] = self._message_cache[msg.href]
                        else:
                            msg_dict["content"] = None
                            missing_content_hrefs.append(msg.href)
                    else:
                        msg_dict["content"] = None
                    
                    result.append(msg_dict)

                if missing_content_hrefs and self.hass:
                    self._start_background_message_fetcher(missing_content_hrefs)

                # Oznacz wiadomości, na które rodzic już odpowiedział (tylko dla AI;
                # pole 'odpowiedziano' nie jest wystawiane w atrybutach sensora).
                # Bez podsumowania AI nie pytamy Librusa o folder "Wysłane".
                if self.options.get("ai_summary_enabled", False):
                    try:
                        wyslane = await loop.run_in_executor(None, _pobierz_wyslane, client)
                        _oznacz_odpowiedziane(result, wyslane)
                    except Exception as sent_ex:
                        _LOGGER.debug("Wysłane: nie udało się pobrać listy: %s", sent_ex)

                return result

            except TokenError as ex:
                if self._obsluz_brak_dostepu("wiadomosci"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching messages (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get messages after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get messages: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_homework(self):
        """Get upcoming homework assignments from Librus (next 30 days)."""
        if self._modul_niedostepny("zadania"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.homework import get_homework
                from datetime import date as _date, timedelta

                today = _date.today()
                date_from = today.strftime("%Y-%m-%d")
                date_to = (today + timedelta(days=30)).strftime("%Y-%m-%d")

                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(
                    None, get_homework, self._client, date_from, date_to
                )

            except TokenError:
                if self._obsluz_brak_dostepu("zadania"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching homework (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get homework after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get homework: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_schedule(self):
        """Get upcoming calendar events from Librus (current + next month, filtered to future dates)."""
        if self._modul_niedostepny("terminarz"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from .terminarz import get_schedule
                from datetime import date as _date
                import calendar

                today = _date.today()
                loop = asyncio.get_running_loop()

                def _fetch_two_months():
                    events = []
                    for year, month in [
                        (today.year, today.month),
                        (
                            today.year + 1 if today.month == 12 else today.year,
                            1 if today.month == 12 else today.month + 1,
                        ),
                    ]:
                        monthly = get_schedule(self._client, str(month).zfill(2), str(year))
                        for day_num, day_events in monthly.items():
                            event_date = _date(year, month, int(day_num))
                            if event_date < today:
                                continue
                            dni = ["Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela"]
                            for ev in day_events:
                                szczegoly = _szczegoly_zdarzenia(ev.data)

                                events.append({
                                    "data": event_date.strftime("%Y-%m-%d"),
                                    "tydzien": dni[event_date.weekday()],
                                    "tytul": ev.title,
                                    "rodzaj": _rodzaj_zdarzenia(ev.title, ev.href),
                                    "przedmiot": _przedmiot_zdarzenia(ev.subject, ev.title),
                                    "godzina": ev.hour,
                                    # Koniec wpisu i link do spotkania online (#64)
                                    "godzina_do": getattr(ev, "hour_to", ""),
                                    "link": getattr(ev, "link", ""),
                                    "numer_lekcji": ev.number,
                                    "szczegoly": szczegoly,
                                    "href": ev.href,
                                    "data_dodania": getattr(ev, "add_date", ""),
                                })
                    return sorted(events, key=lambda e: e["data"])

                return await loop.run_in_executor(None, _fetch_two_months)

            except TokenError:
                if self._obsluz_brak_dostepu("terminarz"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching schedule (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get schedule after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get schedule: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_dzd(self, date_from: str, date_to: str):
        """Pobierz zajęcia dodatkowe (DZD) z gateway API.

        Osobny endpoint /gateway/api/2.0/Timetables/OtherActivitiesRegister,
        którego biblioteka librus-apix nie zna. Autoryzacja jak w
        get_gateway_attendance: świeży oauth, potem client.get. Best-effort —
        przy dowolnym błędzie zwraca [] (plan pokaże się bez DZD).
        """
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return []
            client = self._client
            loop = asyncio.get_running_loop()

            def _fetch():
                _ensure_oauth(client)
                url = (
                    "%s/gateway/api/2.0/Timetables/OtherActivitiesRegister"
                    "?dateFrom=%s&dateTo=%s&hideOutdatedEntries=false"
                    % (client.BASE_URL, date_from, date_to)
                )
                resp = client.get(url)
                if resp.status_code == 401:
                    _ensure_oauth(client, force_refresh=True)
                    resp = client.get(url)
                payload = resp.json() or {}
                data = payload.get("data")
                if data is None:
                    _LOGGER.warning(
                        "DZD: brak pola 'data' (HTTP %s): %s",
                        getattr(resp, "status_code", "?"), str(payload)[:200],
                    )
                    return []
                return data

            return await loop.run_in_executor(None, _fetch)
        except Exception as dzd_ex:
            _LOGGER.warning("DZD: nie udało się pobrać zajęć dodatkowych: %s", dzd_ex)
            return []

    async def async_get_zsk(self, date_from: str, date_to: str):
        """Pobierz ZŚK i Nauczanie Indywidualne."""
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return []
            client = self._client
            loop = asyncio.get_running_loop()

            def _fetch():
                _ensure_oauth(client)

                results = []
                for endpoint in ["IndividualLearningPath", "OneToOneLearningPlan"]:
                    url = (
                        "%s/gateway/api/2.0/Timetables/%s"
                        "?dateFrom=%s&dateTo=%s&hideOutdatedEntries=false"
                        % (client.BASE_URL, endpoint, date_from, date_to)
                    )
                    resp = client.get(url)
                    if resp.status_code == 401:
                        _ensure_oauth(client, force_refresh=True)
                        resp = client.get(url)
                    payload = resp.json() or {}
                    data = payload.get("data")
                    if data is None:
                        _LOGGER.warning(
                            "ZŚK: brak pola 'data' dla %s (HTTP %s): %s",
                            endpoint,
                            getattr(resp, "status_code", "?"),
                            str(payload)[:200],
                        )
                        continue
                    results.extend(data)
                return results

            return await loop.run_in_executor(None, _fetch)
        except Exception as ex:
            _LOGGER.warning("ZŚK: nie udało się pobrać: %s", ex)
            return []

    async def async_get_notices(self):
        """Pobierz uwagi o zachowaniu z gateway API."""
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return []
            client = self._client
            loop = asyncio.get_running_loop()

            def _fetch():
                _ensure_oauth(client)
                resp = client.get(f"{client.BASE_URL}/gateway/api/2.0/Notices")
                if resp.status_code == 401:
                    _ensure_oauth(client, force_refresh=True)
                    resp = client.get(f"{client.BASE_URL}/gateway/api/2.0/Notices")
                payload = resp.json() or {}
                data = payload.get("Notices", [])
                
                # Czasem zalezy to od API, spróbujmy tez innej sciezki:
                if not data and "data" in payload:
                    data = payload.get("data", [])
                    
                result = []
                for notice in data:
                    cat = notice.get("Category", {})
                    teacher = notice.get("Teacher", {})
                    
                    result.append({
                        "data": notice.get("CreationDate", "")[:10],
                        "nauczyciel": f"{teacher.get('FirstName', '')} {teacher.get('LastName', '')}".strip(),
                        "kategoria": cat.get("Name", "Uwaga"),
                        "tresc": notice.get("Content", ""),
                        "typ": cat.get("Type", "Neutral") # Możliwe wartosci: Positive, Negative, Neutral
                    })
                return result

            return await loop.run_in_executor(None, _fetch)
        except Exception as ex:
            _LOGGER.warning("Uwagi: nie udało się pobrać uwag: %s", ex)
            return []

    async def async_get_timetable(self):
        """Get timetable (plan lekcji) from Librus."""
        if self._modul_niedostepny("plan"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None
                client = self._client

                from .plan_lekcji import get_timetable
                from datetime import date as _date, datetime, timedelta

                today = _date.today()
                monday = today - timedelta(days=today.weekday())
                next_monday = monday + timedelta(days=7)

                loop = asyncio.get_running_loop()
                
                def _fetch_two_weeks():
                    tt1 = get_timetable(client, datetime.combine(monday, datetime.min.time()))
                    tt2 = get_timetable(client, datetime.combine(next_monday, datetime.min.time()))
                    return tt1 + tt2

                # LOCAL PATCH (DZD): zajęcia dodatkowe idą osobnym gateway-endpointem
                # (async_get_dzd). Sekwencyjnie po planie — obie funkcje dzielą tę samą
                # sesję requests klienta, więc nie wolno ich puścić równolegle.
                timetable = await loop.run_in_executor(None, _fetch_two_weeks)
                d_from = monday.strftime("%Y-%m-%d")
                d_to = (next_monday + timedelta(days=6)).strftime("%Y-%m-%d")
                dzd_events = await self.async_get_dzd(d_from, d_to)
                zsk_events = await self.async_get_zsk(d_from, d_to)

                result = []
                hour_to_num = {}
                dni_nazwy = ["Poniedziałek", "Wtorek", "Środa", "Czwartek", "Piątek", "Sobota", "Niedziela"]
                
                # We have 14 days starting from 'monday'
                # We want 7 days starting from 'today'
                # 'today' is at index 'today.weekday()'
                start_idx = today.weekday()
                
                for i in range(start_idx, start_idx + 7):
                    day = timetable[i]
                    day_date = (monday + timedelta(days=i)).strftime("%Y-%m-%d")
                    dzien_tyg = dni_nazwy[i % 7]
                    
                    day_list = []
                    for period in day:
                        if period.subject:
                            subject = period.subject
                            teacher_and_classroom = period.teacher_and_classroom

                            if "-" in subject:
                                suffix_that_got_prepended = "-".join(subject.split("-")[1:])
                                if teacher_and_classroom.startswith(suffix_that_got_prepended + "-"):
                                    teacher_and_classroom = teacher_and_classroom[len(suffix_that_got_prepended) + 1:]


                            odwolana = False
                            zastepstwo = False
                            po_zmianie = None
                            if period.info:
                                for info_key, info_val in period.info.items():
                                    k_low = info_key.lower()
                                    # Przesunięcie odwołuje lekcję tylko we wpisie przekreślonym
                                    # (przeniesionej stąd); przeniesiona tutaj się odbywa (#59).
                                    przesuniecie = k_low == "p" or "przesunię" in k_low
                                    if k_low in ("o", "n") or "odwołane" in k_low or "okienko" in k_low or "zajęcia odwołane" in k_low or "nieobecność" in k_low:
                                        odwolana = True
                                    if przesuniecie and getattr(period, "skreslony", True):
                                        odwolana = True
                                    if k_low == "z" or "zastępstwo" in k_low:
                                        zastepstwo = True

                                    if isinstance(info_val, dict):
                                        subject = subject.strip().replace("\n", " ")
                                        teacher_and_classroom = teacher_and_classroom.strip()

                                        subject_swap = info_val.get("subject_swap", "").strip()
                                        old_subject = subject_swap.split("->")[0].strip() if "->" in subject_swap else subject_swap
                                        if old_subject and old_subject.lower() != subject.lower():
                                            subject = f"{old_subject} ➔ {subject}"
                                        
                                        teacher_swap = info_val.get("teacher_swap", "").strip()
                                        classroom_swap = info_val.get("classroom_swap", "").strip()
                                        
                                        curr_teacher, curr_room = _rozdziel_nauczyciela_i_sale(teacher_and_classroom)

                                        new_teacher = curr_teacher
                                        if teacher_swap:
                                            old_teacher = teacher_swap.split("->")[0].strip() if "->" in teacher_swap else teacher_swap
                                            if old_teacher and not curr_teacher.startswith(old_teacher):
                                                new_teacher = f"({old_teacher} ➔ {curr_teacher})"
                                                
                                        new_room = curr_room
                                        if classroom_swap:
                                            old_room = classroom_swap.split("->")[0].strip() if "->" in classroom_swap else classroom_swap
                                            if old_room and old_room != _numer_sali(curr_room):
                                                if not curr_room or curr_room == "[brak]":
                                                    new_room = f"({old_room} ➔ brak)"
                                                else:
                                                    new_room = f"({old_room} ➔ {curr_room})"
                                                
                                        if new_teacher and new_room:
                                            teacher_and_classroom = f"{new_teacher} - {new_room}"
                                        elif new_teacher:
                                            teacher_and_classroom = new_teacher
                                        elif new_room:
                                            teacher_and_classroom = f"Sala {new_room}"
                                        # Bez ponownego dzielenia złożonego tekstu (#62)
                                        po_zmianie = (new_teacher, new_room)
                                        break

                            if po_zmianie is not None:
                                nauczyciel, sala = po_zmianie
                            else:
                                nauczyciel, sala = _rozdziel_nauczyciela_i_sale(teacher_and_classroom)

                            lekcja_dict = {
                                "przedmiot": subject,
                                "nauczyciel_i_sala": teacher_and_classroom,
                                "godzina_od": period.date_from,
                                "godzina_do": period.date_to,
                                "data": period.date or day_date,
                                "numer": period.number,
                                "zdarzenie": None,
                            }
                            # Zawsze te same klucze - szablony kart (tryb scisly) nie moga
                            # trafiac na brakujace pole, np. l.sala
                            lekcja_dict["odwolana"] = bool(odwolana)
                            lekcja_dict["zastepstwo"] = bool(zastepstwo)
                            lekcja_dict["nauczyciel"] = nauczyciel or ""
                            lekcja_dict["sala"] = sala or ""
                            day_list.append(lekcja_dict)
                            if period.date_from and period.number is not None:
                                hour_to_num.setdefault(period.date_from, period.number)
                    result.append({
                        "dzien_tygodnia": dzien_tyg,
                        "data": day_date,
                        "lekcje": day_list
                    })

                # LOCAL PATCH: wlej DZD oraz ZŚK do właściwych dni po dacie.
                by_date = {_d["data"]: _d for _d in result}
                touched = set()

                if dzd_events:
                    for ev in dzd_events:
                        try:
                            if str(ev.get("status", "")).upper().startswith("CANCEL"):
                                continue
                            _d = by_date.get(ev.get("date"))
                            if _d is None:
                                continue
                            start = (ev.get("startTime") or "")[:5]
                            end = (ev.get("endTime") or "")[:5]
                            room = ev.get("classroom") or {}
                            sala = room.get("name") or room.get("symbol") or ""
                            teacher = ev.get("teacherName") or ""
                            nis = ("%s  s. %s" % (teacher, sala)).strip() if sala else teacher
                            lekcje = _d.setdefault("lekcje", [])
                            title = ev.get("title") or "Zajęcia dodatkowe"
                            if any(x.get("godzina_od") == start and x.get("przedmiot") == title for x in lekcje):
                                continue
                            lekcje.append({
                                "przedmiot": title,
                                "nauczyciel_i_sala": nis,
                                "nauczyciel": teacher,
                                "sala": sala,
                                "godzina_od": start,
                                "godzina_do": end,
                                "data": ev.get("date"),
                                "numer": hour_to_num.get(start),
                                "dzd": True,
                                "odwolana": False,
                                "zastepstwo": False,
                                "zdarzenie": None,
                            })
                            touched.add(ev.get("date"))
                        except Exception as merge_ex:
                            _LOGGER.debug("DZD: pominięto wpis: %s", merge_ex)

                if zsk_events:
                    for ev in zsk_events:
                        try:
                            _d = by_date.get(ev.get("date"))
                            if _d is None:
                                continue
                            start = (ev.get("startTime") or "")[:5]
                            end = (ev.get("endTime") or "")[:5]
                            room = ev.get("classroom") or {}
                            sala = room.get("symbol") or room.get("name") or ""
                            teacher = ev.get("teacherName") or ""
                            nis = ("%s  s. %s" % (teacher, sala)).strip() if sala else teacher
                            lekcje = _d.setdefault("lekcje", [])
                            title = ev.get("subject") or ev.get("title") or "ZŚK"
                            is_canceled = str(ev.get("status", "")).upper().startswith("CANCEL")
                            if any(x.get("godzina_od") == start and title in x.get("przedmiot", "") for x in lekcje):
                                continue

                            lekcje.append({
                                "przedmiot": f"{title} [ZŚK]",
                                "nauczyciel_i_sala": nis,
                                "nauczyciel": teacher,
                                "sala": sala,
                                "godzina_od": start,
                                "godzina_do": end,
                                "data": ev.get("date"),
                                "numer": hour_to_num.get(start),
                                "dzd": False,
                                "zsk": True,
                                "odwolana": is_canceled,
                                "zastepstwo": False,
                                "zdarzenie": None,
                            })
                            touched.add(ev.get("date"))
                        except Exception as merge_ex:
                            _LOGGER.debug("ZŚK: pominięto wpis: %s", merge_ex)

                for dt in touched:
                    by_date[dt]["lekcje"].sort(key=lambda x: (x.get("godzina_od") or "99:99"))

                return result

            except TokenError:
                if self._obsluz_brak_dostepu("plan"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching timetable (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get timetable after re-authentication.")
                    return None
            except Exception as ex:
                if type(ex).__name__ == "ParseError":
                    _LOGGER.info("Brak planu lekcji w tym tygodniu (wakacje/brak danych). Zwracam pusty plan.")
                    return []
                _LOGGER.error(
                    "Failed to get timetable: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_student_information(self):
        """Get student information from Librus."""
        if self._modul_niedostepny("informacje"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.student_information import get_student_information

                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(None, get_student_information, self._client)

            except TokenError:
                if self._obsluz_brak_dostepu("informacje"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching student information (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    _LOGGER.error("Failed to get student information after re-authentication.")
                    return None
            except Exception as ex:
                _LOGGER.error(
                    "Failed to get student information: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_attendance(self):
        """Get attendance from Librus."""
        if self._modul_niedostepny("frekwencja"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.attendance import get_attendance
                loop = asyncio.get_running_loop()
                attendance = await loop.run_in_executor(None, get_attendance, self._client)
                
                result = []
                if attendance:
                    for sem in attendance:
                        for a in sem:
                            result.append({
                                "symbol": getattr(a, "symbol", ""),
                                "typ": getattr(a, "type", ""),
                                "data": getattr(a, "date", ""),
                                "przedmiot": getattr(a, "subject", ""),
                                "nauczyciel": getattr(a, "teacher", ""),
                                "godzina": getattr(a, "period", 0)
                            })
                return result
            except TokenError:
                if self._obsluz_brak_dostepu("frekwencja"):
                    return None
                _LOGGER.debug("Token expired fetching attendance (attempt %d/2), re-authenticating...", attempt + 1)
                self._reset_auth()
                if attempt == 1:
                    return None
            except Exception as ex:
                if type(ex).__name__ == "ParseError":
                    return []
                _LOGGER.error("Failed to get attendance: %s", ex)
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_announcements(self):
        """Get announcements from Librus."""
        if self._modul_niedostepny("ogloszenia"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None

                from librus_apix.announcements import get_announcements
                loop = asyncio.get_running_loop()
                ann = await loop.run_in_executor(None, get_announcements, self._client)
                
                result = []
                if ann:
                    for a in ann:
                        result.append({
                            "tytul": getattr(a, "title", ""),
                            "nadawca": getattr(a, "author", ""),
                            "opis": getattr(a, "description", ""),
                            "data": getattr(a, "date", "")
                        })
                return result
            except TokenError:
                if self._obsluz_brak_dostepu("ogloszenia"):
                    return None
                _LOGGER.debug("Token expired fetching announcements (attempt %d/2), re-authenticating...", attempt + 1)
                self._reset_auth()
                if attempt == 1:
                    return None
            except Exception as ex:
                if type(ex).__name__ == "ParseError":
                    return []
                _LOGGER.error("Failed to get announcements: %s", ex)
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_completed_lessons(self, days: int = 7):
        """Pobierz zrealizowane lekcje (tematy) z ostatnich `days` dni.

        Strona "Zrealizowane lekcje" jest stronicowana po 15 wpisow. Pobieramy
        wszystkie strony z zakresu (max 10) i usuwamy duplikaty - Librus
        przy numerze strony poza zakresem zwraca ostatnia strone.

        Wiersze parsujemy sami (_parse_completed_lessons), bo
        librus_apix.completed_lessons zaklada stala liczbe kolumn, a czesc
        szkol ma dodatkowa kolumne "e-Tablica" - wtedy biblioteka zwraca
        pusta frekwencje zamiast "ob"/"nb".
        """
        if self._modul_niedostepny("tematy"):
            return None
        for attempt in range(2):
            try:
                if not self._client or not self._token:
                    if not await self.async_authenticate():
                        return None
                client = self._client

                from datetime import date as _date, timedelta

                today = _date.today()
                date_from = (today - timedelta(days=days)).strftime("%Y-%m-%d")
                date_to = today.strftime("%Y-%m-%d")

                def _fetch_all_pages():
                    last_post = {}
                    orig_post = client.post
                    def _caching_post(url, data=None, **kwargs):
                        if url == client.COMPLETED_LESSONS_URL and data and data.get("numer_strony1001") == 0:
                            if "page_0" in last_post:
                                return last_post["page_0"]
                            resp = orig_post(url, data=data, **kwargs)
                            last_post["page_0"] = resp
                            return resp
                        return orig_post(url, data=data, **kwargs)

                    try:
                        client.post = _caching_post
                        from librus_apix.completed_lessons import get_max_page_number
                        try:
                            max_pages = get_max_page_number(client, date_from, date_to)
                        except Exception:
                            max_pages = 0

                        lessons = []
                        seen = set()
                        for page in range(min(max_pages, 9) + 1):
                            resp = client.post(
                                client.COMPLETED_LESSONS_URL,
                                data={
                                    "data1": date_from,
                                    "data2": date_to,
                                    "filtruj_id_przedmiotu": -1,
                                    "numer_strony1001": page,
                                    "porcjowanie_pojemnik1001": 1001,
                                },
                            )
                            html = resp.text if hasattr(resp, "text") else str(resp)
                            for lesson in _parse_completed_lessons(html):
                                key = (lesson["data"], lesson["numer"], lesson["przedmiot"], lesson["temat"])
                                if key in seen:
                                    continue
                                seen.add(key)
                                lessons.append(lesson)
                        return lessons
                    finally:
                        client.post = orig_post

                loop = asyncio.get_running_loop()
                result = await loop.run_in_executor(None, _fetch_all_pages)
                # Najnowszy dzien na poczatku, w obrebie dnia wg numeru lekcji
                result.sort(key=lambda l: (l["numer"] if l["numer"] is not None else 99))
                result.sort(key=lambda l: l["data"], reverse=True)
                return result

            except TokenError:
                if self._obsluz_brak_dostepu("tematy"):
                    return None
                _LOGGER.debug(
                    "Token expired fetching completed lessons (attempt %d/2), re-authenticating...",
                    attempt + 1,
                )
                self._reset_auth()
                if attempt == 1:
                    return None
            except Exception as ex:
                if type(ex).__name__ == "ParseError":
                    return []
                _LOGGER.error(
                    "Failed to get completed lessons: %s",
                    ex, exc_info=_z_tracebackiem(),
                )
                # Bez ponawiania: blad nie wynika z wygaslego tokena,
                # druga proba tylko zdublowalaby zapytania. Ponowi nastepny cykl.
                return None

    async def async_get_attendance_stats(self):
        """Pobierz wszystkie wpisy frekwencji (takze obecnosci) z gateway API.

        Potrzebne do wyliczenia procentu frekwencji - strona HTML pokazuje
        tylko nieobecnosci/spoznienia. Best-effort: przy bledzie zwraca None
        (czujnik pokaze wtedy dane bez procentu).
        Zwraca liste (symbol, semestr), np. ("ob", 1).
        """
        types = {
            "1": "nb",
            "2": "sp",
            "3": "u",
            "4": "zw",
            "100": "ob",
            "1266": "wy",
            "2022": "k",
            "2829": "sz",
        }
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return None
            client = self._client
            loop = asyncio.get_running_loop()

            def _fetch():
                _ensure_oauth(client)
                resp = client.get(client.GATEWAY_API_ATTENDANCE)
                if resp.status_code == 401:
                    _ensure_oauth(client, force_refresh=True)
                    resp = client.get(client.GATEWAY_API_ATTENDANCE)
                payload = resp.json() or {}
                attendances = payload.get("Attendances")
                if attendances is None:
                    _LOGGER.warning(
                        "Frekwencja: brak pola 'Attendances' (HTTP %s): %s",
                        getattr(resp, "status_code", "?"), str(payload)[:200],
                    )
                    return None
                result = []
                for a in attendances:
                    type_id = str((a.get("Type") or {}).get("Id", ""))
                    result.append((types.get(type_id, "inne"), a.get("Semester")))
                return result

            return await loop.run_in_executor(None, _fetch)
        except Exception as ex:
            _LOGGER.warning("Frekwencja: nie udało się pobrać statystyk: %s", ex)
            return None

    async def async_get_notes(self):
        """Pobierz uwagi z gateway API (Notes, Notes/Categories, Users).

        Best-effort: przy bledzie zwraca None (czujnik zostawi poprzednie dane).
        Zwraca liste uwag od najnowszej.
        """
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return None
            client = self._client
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(None, _fetch_notes, client)
        except Exception as ex:
            _LOGGER.warning("Uwagi: nie udało się pobrać: %s", ex)
            return None


    async def async_get_teacher_assignments(self):
        """Pobierz zadania od nauczycieli (HomeWorkAssignments, widoczne na koncie ucznia).

        Best-effort: przy bledzie zwraca None (czujnik zostawi poprzednie dane).
        """
        if self._modul_niedostepny("zadania_nauczyciela"):
            return None
        try:
            if not self._client or not self._token:
                if not await self.async_authenticate():
                    return None
            client = self._client
            loop = asyncio.get_running_loop()
            return await loop.run_in_executor(
                None, _fetch_teacher_assignments, client, self._slowniki
            )
        except PermissionError:
            # Konto bez tego modulu (np. rodzica): pusta lista, ponowna proba za dobe
            self._brak_dostepu["zadania_nauczyciela"] = time.monotonic() + self.BRAK_DOSTEPU_BLOKADA
            _LOGGER.debug("Konto %s nie ma dostępu do zadań od nauczycieli", self.username)
            return []
        except TokenError:
            if not self._obsluz_brak_dostepu("zadania_nauczyciela"):
                self._reset_auth()
            return None
        except Exception as ex:
            _LOGGER.warning("Zadania od nauczycieli: nie udało się pobrać: %s", ex)
            return None


_RODZAJ_UWAGI = {0: "negatywna", 1: "pozytywna", 2: "neutralna"}
# Slowniki zadan od nauczycieli (lekcje, przedmioty, kategorie, osoby) pobieramy
# jako listy i odswiezamy najwyzej co tyle sekund - nawet gdy brakuje w nich Id
SLOWNIK_ODSWIEZANIE = 6 * 3600


def _slownik(client, api: str, slowniki: dict, zasob: str, klucz_listy: str, wartosc, potrzebne: set) -> dict:
    """Slownik Id -> wartosc z listy gateway API (z pamiecia podreczna).

    Pobiera liste ponownie, gdy brakuje w niej potrzebnego Id, ale najwyzej
    raz na SLOWNIK_ODSWIEZANIE (nowa kategoria pojawi sie bez restartu HA).
    """
    wpis = slowniki.get(zasob)
    teraz = time.monotonic()
    if wpis is not None and (
        potrzebne <= wpis["dane"].keys() or teraz - wpis["czas"] < SLOWNIK_ODSWIEZANIE
    ):
        return wpis["dane"]
    dane = wpis["dane"] if wpis else {}
    try:
        lista = (client.get(api + zasob).json() or {}).get(klucz_listy)
        if isinstance(lista, list):
            dane = {e["Id"]: wartosc(e) for e in lista if isinstance(e, dict) and "Id" in e}
    except Exception as ex:
        _LOGGER.debug("Nie udało się pobrać %s: %s", zasob, ex)
    slowniki[zasob] = {"dane": dane, "czas": teraz}
    return dane


def _id(ref) -> Any:
    return ref.get("Id") if isinstance(ref, dict) else None


def _fetch_teacher_assignments(client, slowniki: dict) -> list | None:
    """Pobierz i zmapuj zadania od nauczycieli (wywolywane w executorze)."""
    _ensure_oauth(client)
    api = client.BASE_URL + "/gateway/api/2.0/"
    resp = client.get(api + "HomeWorkAssignments")
    if resp.status_code == 401:
        _ensure_oauth(client, force_refresh=True)
        resp = client.get(api + "HomeWorkAssignments")
    # 403 albo 401 takze po odswiezeniu tokenu (np. konto rodzica) = brak modulu
    if resp.status_code in (401, 403):
        raise PermissionError(f"Brak dostępu do HomeWorkAssignments (HTTP {resp.status_code})")
    odpowiedz = resp.json() or {}
    zadania = odpowiedz.get("HomeWorkAssignments")
    kod_bledu = str(odpowiedz.get("Code") or "").lower()
    if zadania is None and any(k in kod_bledu for k in ("access", "unauthorized", "forbidden", "deny")):
        raise PermissionError(f"Brak dostępu do HomeWorkAssignments ({odpowiedz.get('Code')})")
    if zadania is None:
        _LOGGER.warning("Zadania od nauczycieli: brak pola 'HomeWorkAssignments'")
        return None
    if not zadania:
        return []

    def potrzebne(pole):
        return {_id(z.get(pole)) for z in zadania} - {None}

    # Adres lekcji z API (".../Lesson/<id>") zwraca 404 - przedmiot bierzemy z listy Lessons
    lekcje = _slownik(client, api, slowniki, "Lessons", "Lessons",
                      lambda e: _id(e.get("Subject")), potrzebne("Lesson"))
    przedmioty = _slownik(client, api, slowniki, "Subjects", "Subjects",
                          lambda e: (e.get("Name") or "").strip(), set(lekcje.values()) - {None})
    kategorie = _slownik(client, api, slowniki, "HomeWorkAssignments/Categories", "Categories",
                         lambda e: (e.get("CategoryName") or e.get("Name") or "").strip(),
                         potrzebne("Category"))
    osoby = _slownik(client, api, slowniki, "Users", "Users",
                     lambda e: f"{e.get('LastName', '')} {e.get('FirstName', '')}".strip(),
                     potrzebne("Teacher"))
    for z in zadania:
        z["_przedmiot"] = przedmioty.get(lekcje.get(_id(z.get("Lesson"))), "")
        z["_kategoria"] = kategorie.get(_id(z.get("Category")), "")
        z["_nauczyciel"] = osoby.get(_id(z.get("Teacher")), "")
    return _map_teacher_assignments(zadania)


def _map_teacher_assignments(zadania: list) -> list:
    """Zamien surowe zadania od nauczycieli na liste slownikow (wg terminu)."""
    result = []
    for z in zadania:
        result.append({
            "id": z.get("Id"),
            "temat": (z.get("Topic") or "").strip(),
            "tresc": (z.get("Text") or "").strip(),
            "przedmiot": z.get("_przedmiot", ""),
            "kategoria": z.get("_kategoria", ""),
            "nauczyciel": z.get("_nauczyciel", ""),
            "data": (z.get("Date") or "")[:10],
            "termin": (z.get("DueDate") or "")[:10],
            "przeczytane": bool(z.get("StudentsWhoRead")),
            "zrobione": bool(z.get("StudentsWhoMarkedAsDone")),
            "pliki": len(z.get("HomeworkAssigmentFiles") or []),
            "trzeba_odeslac_plik": bool(z.get("MustSendAttachFile")),
        })
    return sorted(result, key=lambda z: (z["termin"], z["id"] or 0))


def _fetch_notes(client) -> list | None:
    """Pobierz i zmapuj uwagi (wywolywane w executorze)."""
    _ensure_oauth(client)
    api = client.BASE_URL + "/gateway/api/2.0/"
    resp = client.get(api + "Notes")
    if resp.status_code == 401:
        _ensure_oauth(client, force_refresh=True)
        resp = client.get(api + "Notes")
    payload = resp.json() or {}
    notes = payload.get("Notes")
    if notes is None:
        _LOGGER.warning("Uwagi: brak pola 'Notes': %s", str(payload)[:200])
        return None
    if not notes:
        return []
    kategorie = getattr(client, "_notice_categories_cache", None)
    if not isinstance(kategorie, dict):
        try:
            kategorie = {
                c["Id"]: c.get("CategoryName", "")
                for c in client.get(api + "Notes/Categories").json().get("Categories", [])
            }
            client._notice_categories_cache = kategorie
        except Exception as ex:  # bez kategorii tez sie da
            _LOGGER.debug("Nie udało się pobrać kategorii uwag: %s", ex)
            kategorie = {}
    osoby = getattr(client, "_notice_users_cache", None)
    if not isinstance(osoby, dict):
        try:
            users = client.get(api + "Users").json().get("Users", [])
            osoby = {u["Id"]: f"{u.get('LastName', '')} {u.get('FirstName', '')}".strip() for u in users}
            client._notice_users_cache = osoby
        except Exception as ex:
            _LOGGER.debug("Nie udało się pobrać użytkowników dla uwag: %s", ex)
            osoby = {}
    return _map_notes(notes, kategorie, osoby)


def _map_notes(notes: list, kategorie: dict, osoby: dict) -> list:
    """Zamien surowe uwagi z API na liste slownikow (od najnowszej)."""
    result = []
    for n in notes:
        positive = n.get("Positive")
        result.append({
            "id": n.get("Id"),
            "data": (n.get("Date") or "")[:10],
            "tresc": (n.get("Text") or "").strip(),
            "rodzaj": _RODZAJ_UWAGI.get(positive, "inna"),
            "kategoria": kategorie.get((n.get("Category") or {}).get("Id"), ""),
            "nauczyciel": osoby.get((n.get("Teacher") or {}).get("Id"), ""),
        })
    return sorted(result, key=lambda u: (u["data"], u["id"] or 0), reverse=True)


async def async_setup(hass: HomeAssistant, config: Dict[str, Any]) -> bool:
    """Set up the Librus APIX component."""
    hass.data.setdefault(DOMAIN, {})
    
    if DOMAIN in config:
        username = config[DOMAIN][CONF_USERNAME]
        password = config[DOMAIN][CONF_PASSWORD]
        
        client = LibrusApiClient(username, password)
        hass.data[DOMAIN]["client"] = client
        
        # Test authentication
        if not await client.async_authenticate():
            _LOGGER.error("Failed to authenticate")
            return False

    def _is_librus_client(obj) -> bool:
        return (
            isinstance(obj, LibrusApiClient)
            or getattr(obj, "__class__", None).__name__ == "LibrusApiClient"
            or hasattr(obj, "async_get_messages")
        )

    async def handle_get_message(call):
        """Obsluga wywolania pobierania wiadomosci."""
        url = call.data.get("url")
        # Szablon z samym numerem wiadomosci HA zamienia na int (#63)
        if url is not None and not isinstance(url, str):
            url = str(url)
        url = (url or "").strip()
        if not url:
            _LOGGER.error("Brak URL wiadomosci")
            return {"content": None, "error": "Brak URL wiadomosci"}

        entity_id = call.data.get("entity_id")
        client = None

        # 1. Jesli podano jawne entity_id (np. sensor wiadomosci danego ucznia)
        if entity_id:
            try:
                from homeassistant.helpers import entity_registry as er
                ent_reg = er.async_get(hass)
                reg_entry = ent_reg.async_get(entity_id)
                cfg_id = getattr(reg_entry, "config_entry_id", None)
                if cfg_id:
                    candidate = hass.data.get(DOMAIN, {}).get(cfg_id)
                    if _is_librus_client(candidate):
                        client = candidate
            except Exception as ex:
                _LOGGER.debug("Nie udalo sie dopasowac klienta po entity_id %s: %s", entity_id, ex)

        # 2. Jesli nie wskazano klienta jawnie, sprobuj dopasowac ucznia po URL wiadomosci
        if not client:
            for entry_id, entry_data in hass.data.get(DOMAIN, {}).items():
                if _is_librus_client(entry_data):
                    # Sprawdz czy URL jest w cache wiadomosci tego klienta
                    if url in getattr(entry_data, "_message_cache", {}):
                        client = entry_data
                        break
                    # Lub w pobranych danych koordynatora
                    coord = getattr(entry_data, "coordinator", None)
                    if coord and getattr(coord, "data", None):
                        msgs = coord.data.get("wiadomosci", [])
                        if any(isinstance(m, dict) and str(m.get("href") or "") == url for m in msgs):
                            client = entry_data
                            break

        # 3. Fallback: wez pierwszego zarejestrowanego klienta (np. pojedynczy uczen lub archiwalny URL)
        if not client:
            for entry_id, entry_data in hass.data.get(DOMAIN, {}).items():
                if _is_librus_client(entry_data):
                    client = entry_data
                    break

        if not client:
            _LOGGER.error("Brak skonfigurowanego klienta Librus")
            return {"content": None, "error": "Brak skonfigurowanego klienta Librus"}

        if not client._client or not client._token:
            if not await client.async_authenticate():
                _LOGGER.error("Nie udalo sie uwierzytelnic")
                return {"content": None, "error": "Nie udalo sie uwierzytelnic klienta"}

        try:
            from librus_apix.messages import message_content
            from contextlib import nullcontext
            import asyncio
            loop = asyncio.get_running_loop()
            lock = getattr(client, "_session_lock", None) or nullcontext()
            async with lock:
                msg_data = await loop.run_in_executor(None, message_content, client._client, url)

            content_str = msg_data.content if hasattr(msg_data, 'content') else str(msg_data)
            _LOGGER.info("Pobrano wiadomosc z %s", url)

            # Lista zalacznikow (#69); blad parsowania nie psuje odczytu tresci
            zalaczniki = []
            try:
                from .zalaczniki import fetch_message_attachments
                async with lock:
                    zalaczniki = await loop.run_in_executor(
                        None, fetch_message_attachments, client._client, url)
            except Exception as att_ex:
                _LOGGER.debug("Nie udalo sie odczytac zalacznikow %s: %s", url, att_ex)

            # Fire event to let user know message was read
            hass.bus.async_fire(
                f"{DOMAIN}_message_read",
                {"url": url, "content": content_str}
            )

            return {"content": content_str, "attachments": zalaczniki}
        except Exception as ex:
            _LOGGER.error("Blad pobierania wiadomosci %s: %s", url, ex)
            return {"content": None, "error": str(ex)}

    hass.services.async_register(
        DOMAIN,
        "get_message",
        handle_get_message,
        supports_response=SupportsResponse.OPTIONAL,
    )

    def _find_client(entity_id, message_id):
        """Klient Librus wskazany przez entity_id lub dopasowany po id wiadomosci."""
        if entity_id:
            try:
                from homeassistant.helpers import entity_registry as er
                reg_entry = er.async_get(hass).async_get(entity_id)
                candidate = hass.data.get(DOMAIN, {}).get(getattr(reg_entry, "config_entry_id", None))
                if _is_librus_client(candidate):
                    return candidate
            except Exception as ex:
                _LOGGER.debug("Nie udalo sie dopasowac klienta po entity_id %s: %s", entity_id, ex)
        klienci = [c for c in hass.data.get(DOMAIN, {}).values() if _is_librus_client(c)]
        for c in klienci:
            coord = getattr(c, "coordinator", None)
            msgs = (getattr(coord, "data", None) or {}).get("wiadomosci", [])
            if message_id in getattr(c, "_message_cache", {}) or any(
                isinstance(m, dict) and str(m.get("href") or "") == message_id for m in msgs
            ):
                return c
        return klienci[0] if klienci else None

    async def handle_download_attachment(call):
        """Pobiera zalacznik wiadomosci do katalogu na dysku HA (#69)."""
        import asyncio
        from contextlib import nullcontext

        from .zalaczniki import download_attachment

        message_id = str(call.data.get("message_id") or "").strip()
        attachment_id = str(call.data.get("attachment_id") or "").strip()
        katalog = str(call.data.get("directory") or "").strip()
        if not (message_id.isdigit() and attachment_id.isdigit()):
            return {"path": None, "error": "Nieprawidlowy message_id lub attachment_id"}
        if not katalog or not hass.config.is_allowed_path(katalog):
            return {"path": None, "error": (
                f"Katalog {katalog or '(brak)'} nie jest dozwolony - dodaj go do "
                "allowlist_external_dirs w configuration.yaml")}

        client = _find_client(call.data.get("entity_id"), message_id)
        if not client:
            return {"path": None, "error": "Brak skonfigurowanego klienta Librus"}
        if not client._client or not client._token:
            if not await client.async_authenticate():
                return {"path": None, "error": "Nie udalo sie uwierzytelnic klienta"}
        try:
            loop = asyncio.get_running_loop()
            lock = getattr(client, "_session_lock", None) or nullcontext()
            async with lock:
                wynik = await loop.run_in_executor(
                    None, download_attachment, client._client, message_id, attachment_id, katalog)
            _LOGGER.info("Pobrano zalacznik %s wiadomosci %s", attachment_id, message_id)
            return {"path": wynik["sciezka"], "name": wynik["nazwa"], "size": wynik["rozmiar"]}
        except Exception as ex:
            _LOGGER.error("Blad pobierania zalacznika %s/%s: %s", message_id, attachment_id, ex)
            return {"path": None, "error": str(ex)}

    hass.services.async_register(
        DOMAIN,
        "download_attachment",
        handle_download_attachment,
        supports_response=SupportsResponse.OPTIONAL,
    )

    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Librus APIX from a config entry."""
    try:
        import soupsieve  # juz zaladowany przy imporcie integracji - bez blokowania
        ss_ver = str(getattr(soupsieve, "__version__", ""))
        if ss_ver in ("3.0", "3.0.0"):
            _LOGGER.error(
                "Wykryto wadliwą wersję biblioteki soupsieve (%s). Powoduje ona brak ocen (Issue #39). "
                "Zaktualizuj bibliotekę soupsieve do wersji 3.0.1+ lub przeładuj zależności integracji.",
                ss_ver,
            )
    except Exception as ss_ex:
        _LOGGER.debug("Nie udało się sprawdzić wersji soupsieve: %s", ss_ex)

    username = entry.data[CONF_USERNAME]
    password = entry.data[CONF_PASSWORD]
    options = entry.options
    
    client = LibrusApiClient(username, password, options, hass=hass)
    
    await client.async_init_cache()
    
    entry.async_on_unload(entry.add_update_listener(update_listener))
    
    coordinator = LibrusDataUpdateCoordinator(hass, client)
    client.coordinator = coordinator
    await coordinator.async_init_study_store(entry.entry_id)

    # Wersja z manifestu (HA trzyma go w pamieci) - cache z innej wersji
    # odswiezamy od razu po starcie zamiast czekac na interwal.
    try:
        integration = await async_get_integration(hass, DOMAIN)
        coordinator.wersja_integracji = str(integration.version) if integration.version else None
    except Exception as ver_ex:
        _LOGGER.debug("Nie udało się odczytać wersji integracji: %s", ver_ex)

    # Spróbuj załadować cache całego stanu z dysku dla natychmiastowego startu
    cached_data = await coordinator.async_load_cached_data()
    if cached_data:
        coordinator.seed_seen_from_cached_data(cached_data)
        coordinator.async_set_updated_data(cached_data)
        wiek = coordinator.wiek_cache()
        # update_interval moze byc None (odpytywanie wylaczone) - wtedy 0,
        # czyli odswiezenie od razu jak przed zmiana.
        interwal = coordinator.update_interval.total_seconds() if coordinator.update_interval else 0
        if wiek is not None and 0 <= wiek < interwal:
            # Dane sa swieze (np. szybki restart HA) - bez zapytan do Librusa
            # przy starcie, odswiezenie dopiero gdy minie interwal od pobrania.
            _LOGGER.debug(
                "Cache %s sprzed %d s - pierwsze odświeżenie za %d s",
                username, int(wiek), int(interwal - wiek),
            )

            async def _odswiez_po_starcie(_now) -> None:
                await coordinator.async_refresh()

            entry.async_on_unload(
                async_call_later(hass, interwal - wiek, _odswiez_po_starcie)
            )
        else:
            entry.async_create_background_task(
                hass,
                coordinator.async_refresh(),
                name=f"{DOMAIN}_{entry.entry_id}_startup_refresh",
            )
    else:
        # Pierwsze uruchomienie bez cache - autoryzacja i pełne pobranie
        if not await client.async_authenticate():
            _LOGGER.error("Failed to authenticate")
            return False
        await coordinator.async_config_entry_first_refresh()
    
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = client
    
    # Setup platforms
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    client = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    if client and getattr(client, "_bg_fetch_task", None) and not client._bg_fetch_task.done():
        client._bg_fetch_task.cancel()

    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    
    return unload_ok

async def update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Handle options update."""
    await hass.config_entries.async_reload(entry.entry_id)