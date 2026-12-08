"""Zalaczniki wiadomosci Librus Synergia (lista i pobieranie).

Biblioteka librus-apix nie obsluguje zalacznikow, wiec strone wiadomosci
parsujemy tutaj. Przycisk pobierania w Synergii wywoluje
otworz_w_nowym_oknie("/wiadomosci/pobierz_zalacznik/<id_wiadomosci>/<id_zalacznika>", ...).
"""

from __future__ import annotations

import logging
import os
import re
from email.message import Message as _Mail
from typing import Any

from bs4 import BeautifulSoup

_LOGGER = logging.getLogger(__name__)

_RE_POBIERZ = re.compile(r"/wiadomosci/pobierz_zalacznik/(\d+)/(\d+)")
POBIERZ_PATH = "/wiadomosci/pobierz_zalacznik/{msg}/{att}"


def parse_attachments(html: str) -> list[dict[str, Any]]:
    """Zwraca liste zalacznikow ze strony wiadomosci: [{id, nazwa, id_wiadomosci}]."""
    soup = BeautifulSoup(html or "", "lxml")
    wynik: list[dict[str, Any]] = []
    widziane: set[str] = set()
    for el in soup.find_all(onclick=True):
        m = _RE_POBIERZ.search(str(el.get("onclick", "")).replace("\\/", "/"))
        if not m or m.group(2) in widziane:
            continue
        widziane.add(m.group(2))
        wiersz = el.find_parent("tr")
        komorka = wiersz.find("td") if wiersz else None
        nazwa = komorka.get_text(" ", strip=True) if komorka else ""
        wynik.append({"id": m.group(2), "nazwa": nazwa, "id_wiadomosci": m.group(1)})
    return wynik


def safe_filename(name: str, fallback: str = "zalacznik") -> str:
    """Sama nazwa pliku, bez katalogow i znakow specjalnych."""
    name = os.path.basename((name or "").replace("\\", "/")).strip().strip(".")
    name = re.sub(r"[^\w.\- ()]", "_", name, flags=re.UNICODE).strip()
    return name[:200] or fallback


def filename_from_headers(headers: Any) -> str | None:
    """Nazwa pliku z Content-Disposition (obsluguje filename i filename*)."""
    cd = (headers or {}).get("content-disposition") if headers else None
    if not cd:
        return None
    mail = _Mail()
    mail["content-disposition"] = cd
    nazwa = mail.get_filename()
    if nazwa:
        return nazwa
    m = re.search(r"filename\*=(?:UTF-8|utf-8)''([^;]+)", cd)
    if m:
        from urllib.parse import unquote
        return unquote(m.group(1))
    return None


def fetch_message_attachments(client: Any, href: str) -> list[dict[str, Any]]:
    """Lista zalacznikow wiadomosci o podanym id/href (synchronicznie)."""
    html = client.get(f"{client.MESSAGE_URL}/{href}").text
    return parse_attachments(html)


def _za_strona_posrednia(client: Any, odp: Any) -> Any:
    """Librus przekierowuje na .../GetFile/<token> (strona 'Pobieranie plikow'),
    a plik jest dopiero pod <adres>/get - przegladarka robi to skryptem."""
    from urllib.parse import urlsplit
    sciezka = urlsplit(str(getattr(odp, "url", "") or "")).path
    typ = (odp.headers.get("content-type") or "").lower()
    if typ.startswith("text/html") and "/GetFile/" in sciezka and not sciezka.endswith("/get"):
        odp = client.get(str(odp.url).split("?")[0].rstrip("/") + "/get")
        if getattr(odp, "status_code", 200) != 200:
            raise RuntimeError(f"Librus zwrocil HTTP {odp.status_code}")
    return odp


def download_attachment(
    client: Any, id_wiadomosci: str, id_zalacznika: str, katalog: str,
    nazwa_z_listy: str | None = None,
) -> dict[str, Any]:
    """Pobiera zalacznik do katalogu. Zwraca {sciezka, nazwa, rozmiar}."""
    id_wiadomosci, id_zalacznika = str(id_wiadomosci), str(id_zalacznika)
    if not (id_wiadomosci.isdigit() and id_zalacznika.isdigit()):
        raise ValueError("Nieprawidlowy identyfikator wiadomosci lub zalacznika")
    odp = client.get(client.BASE_URL + POBIERZ_PATH.format(msg=id_wiadomosci, att=id_zalacznika))
    if getattr(odp, "status_code", 200) != 200:
        raise RuntimeError(f"Librus zwrocil HTTP {odp.status_code}")
    odp = _za_strona_posrednia(client, odp)
    tresc = odp.content
    typ = (odp.headers.get("content-type") or "").lower()
    if typ.startswith("text/html") and b"<html" in tresc[:2000].lower():
        raise RuntimeError("Librus zwrocil strone zamiast pliku (sesja wygasla lub brak dostepu)")
    nazwa = safe_filename(
        filename_from_headers(odp.headers) or nazwa_z_listy or "",
        fallback=f"zalacznik_{id_zalacznika}",
    )
    os.makedirs(katalog, exist_ok=True)
    sciezka = _wolna_sciezka(katalog, nazwa, tresc)
    if not os.path.exists(sciezka):
        with open(sciezka, "wb") as f:
            f.write(tresc)
    return {"sciezka": sciezka, "nazwa": os.path.basename(sciezka), "rozmiar": len(tresc)}


def _ta_sama_tresc(sciezka: str, tresc: bytes) -> bool:
    """Czy istniejacy plik ma dokladnie te sama zawartosc."""
    try:
        if os.path.getsize(sciezka) != len(tresc):
            return False
        with open(sciezka, "rb") as f:
            return f.read() == tresc
    except OSError as ex:
        _LOGGER.debug("Nie udalo sie porownac pliku %s: %s", sciezka, ex)
        return False


def _wolna_sciezka(katalog: str, nazwa: str, tresc: bytes) -> str:
    """Sciezka, ktora nie nadpisze innego pliku: nazwa, nazwa_1, nazwa_2...
    Plik o identycznej tresci jest uzywany ponownie (bez kopii)."""
    rdzen, rozszerzenie = os.path.splitext(nazwa)
    sciezka = os.path.join(katalog, nazwa)
    numer = 0
    while os.path.exists(sciezka):
        if _ta_sama_tresc(sciezka, tresc):
            return sciezka
        numer += 1
        sciezka = os.path.join(katalog, f"{rdzen}_{numer}{rozszerzenie}")
    return sciezka
