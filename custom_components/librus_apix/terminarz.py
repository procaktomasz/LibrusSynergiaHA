"""Terminarz z Librusa z poprawnym numerem lekcji i godzinami (Issue #64, #60).

Odpowiednik `librus_apix.schedule.get_schedule`. Różnice:

- numer lekcji nie jest brany z godziny: biblioteka czyta pierwszą liczbę po
  dwukropku, więc "Czas: 08:55" albo "Godziny: 08:00 do 09:35" dawało numer 8,
- godziny wpisu ("Czas: 08:55 - 10:35", "Godziny: 08:00 do 09:35") trafiają
  do `hour` i nowego `hour_to`,
- odnośniki w komórce (np. przycisk "Dołącz" spotkania online) nie są
  przedmiotem ani tekstem wpisu; adres spotkania trafia do `link`,
- podpowiedź z separatorem "<br>" (nie tylko "<br />") jest dzielona na pola.

Dla zwykłych wpisów (bez godzin i odnośników) wynik jest taki sam jak
z biblioteki. Gdy poprawka trafi do `librus-apix`, moduł można usunąć.
"""
import re
from collections import defaultdict
from typing import DefaultDict, List

from bs4 import BeautifulSoup, NavigableString
from librus_apix.exceptions import ParseError
from librus_apix.helpers import no_access_check
from librus_apix.schedule import Event, _parse_title_into_pairs

_GODZINA = re.compile(r"\b([0-2]?\d:[0-5]\d)\b")
# Wiersz z samymi godzinami wpisu (nie jest przedmiotem)
_WIERSZ_GODZIN = re.compile(r"^\s*(czas|godziny)\s*:", re.IGNORECASE)


def _numer_lekcji(tekst: str):
    """Numer lekcji jak w bibliotece ("nr: 4", "Nr lekcji: 3"), ale nie z godziny."""
    bez_godzin = _GODZINA.sub(" ", tekst)
    znalezione = re.findall(r": ?[0-99]?[0-99]", bez_godzin)
    if not znalezione:
        return "unknown"
    try:
        return int(znalezione[0].replace(": ", "").replace(":", ""))
    except ValueError:
        return "unknown"


def get_schedule(client, month: str, year: str, include_empty: bool = False) -> DefaultDict[int, List[Event]]:
    """Terminarz na dany miesiąc: dzień miesiąca -> lista wpisów (`Event`)."""
    schedule: DefaultDict[int, List[Event]] = defaultdict(list)
    soup = no_access_check(
        BeautifulSoup(
            client.post(client.SCHEDULE_URL, data={"rok": year, "miesiac": month}).text,
            "lxml",
        )
    )
    days = soup.find_all("div", attrs={"class": "kalendarz-dzien"})
    if len(days) < 1:
        raise ParseError("Error in parsing days of the schedule.")
    for day in days:
        numer_dnia = day.find("div", attrs={"class": "kalendarz-numer-dnia"})
        try:
            d = int(numer_dnia.text)
        except (AttributeError, ValueError) as ex:
            raise ParseError("Error while parsing day number") from ex
        if include_empty:
            schedule[d] = []
        for event in day.find_all("tr"):
            td = event.find("td")
            if td is None or isinstance(td, NavigableString):
                continue
            title = td.attrs.get("title", "Nauczyciel: unknown<br />Opis: unknown")
            title = re.sub(r"<br\s*/?>", "<br />", title)
            additional_data = _parse_title_into_pairs(title)

            # Odnośniki (spotkanie online, "Dołącz") - adres zapamiętujemy, z tekstu usuwamy
            link = ""
            for a in td.find_all("a"):
                adres = a.attrs.get("href", "")
                if not link and adres.startswith("http"):
                    link = adres
                a.extract()

            subject = "unspecified"
            span = td.find("span")
            if span is not None:
                subject = span.text
                span.extract()

            delimeter = "###"
            for line in td.select("br"):
                line.replace_with(delimeter)
            tekst = td.text.replace("\xa0", " ")
            data = tekst.replace(", ", "").replace("\n", "").strip().split(delimeter)
            if subject == "unspecified":
                subject = "" if _WIERSZ_GODZIN.match(data[0]) else data[0]
            title = data[1] if len(data) >= 2 else data[0]

            number = _numer_lekcji(tekst)
            godziny = _GODZINA.findall(tekst)
            hour = godziny[0] if godziny else "unknown"
            hour_to = godziny[1] if len(godziny) > 1 else ""

            onclick = td.attrs.get("onclick", "'")
            href_parts = onclick.split("'")[1].split("/") if "'" in onclick else []
            href = "/".join(href_parts[2:]) if len(href_parts) >= 2 else ""

            ev = Event(title, subject, additional_data, str(d), number, hour, href)
            ev.hour_to = hour_to
            ev.link = link
            schedule[d].append(ev)
    return schedule
