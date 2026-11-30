"""Terminarz: godziny wpisu zamiast fałszywego numeru lekcji (Issue #64, #60).

Biblioteka bierze pierwszą liczbę po dwukropku za numer lekcji, więc
"Czas: 08:55" dawało numer 8, a przycisk "Dołącz" trafiał do przedmiotu.
"""

from types import SimpleNamespace
from unittest.mock import MagicMock

from custom_components.librus_apix import LibrusApiClient
from custom_components.librus_apix.terminarz import get_schedule

# Wpis z #64 (dane zanonimizowane)
SPOTKANIE = (
    '<td class="no-border-left no-border-right" '
    'title="Nauczyciel: Kowalska Ewa&lt;br&gt;Opis: Mission X - spotkanie z ekspertem.&lt;br&gt;'
    'Data dodania: 2026-11-27 10:16:13" '
    "onclick=\"location.href='/terminarz/szczegoly/7623657'\">Czas: 08:55&nbsp;-&nbsp;10:35"
    '<a href="https://liblink.pl/abc" target="_blank" onclick="event.stopPropagation();">'
    '<img src="/assets/img/terminarz/video.png" class="right"></a><br>Spotkanie / lekcja online<br>4c SP'
    '<a href="https://liblink.pl/abc" target="_blank" onclick="event.stopPropagation()">'
    '<span class="right">Dołącz</span></a></td>'
)
# Nieobecność nauczyciela z godzinami (#60)
NIEOBECNOSC = (
    "<td title=\"Nauczyciel: unknown<br />Opis: unknown\" "
    "onclick=\"location.href='/terminarz/szczegoly_wolne/1439902'\">"
    "Nieobecność:<br />Nauczyciel: Nowak Jan<br />Godziny: 08:00 do 09:35</td>"
)
# Zwykłe wpisy - zachowanie jak w bibliotece
SPRAWDZIAN = (
    "<td title=\"Nauczyciel: Kowalska Anna<br />Opis: Dzial 1\" "
    "onclick=\"location.href='/terminarz/szczegoly/7'\">Nr lekcji: 3<br /><span>Fizyka</span><br />sprawdzian</td>"
)
ZASTEPSTWO = "<td>Zastępstwo z Nowak Jan na lekcji nr: 4 (wychowanie fizyczne)</td>"


def _html(*komorki, dzien=28):
    wiersze = "".join(f"<tr>{k}</tr>" for k in komorki)
    return (
        f'<html><body><div class="kalendarz-dzien"><div class="kalendarz-numer-dnia">{dzien}</div>'
        f"<table>{wiersze}</table></div></body></html>"
    )


def _klient(html):
    return SimpleNamespace(
        SCHEDULE_URL="https://librus.invalid/terminarz/",
        post=lambda url, data: SimpleNamespace(text=html),
    )


def _wpisy(*komorki):
    return get_schedule(_klient(_html(*komorki)), "11", "2026")[28]


def test_64_spotkanie_online():
    (ev,) = _wpisy(SPOTKANIE)
    assert ev.number == "unknown"
    assert ev.hour == "08:55"
    assert ev.hour_to == "10:35"
    assert ev.subject == ""
    assert ev.title == "Spotkanie / lekcja online"
    assert ev.link == "https://liblink.pl/abc"
    assert ev.href == "szczegoly/7623657"
    assert ev.data["Nauczyciel"] == "Kowalska Ewa"
    assert ev.data["Opis"] == "Mission X - spotkanie z ekspertem."


def test_60_nieobecnosc_nauczyciela_z_godzinami():
    (ev,) = _wpisy(NIEOBECNOSC)
    assert ev.number == "unknown"
    assert ev.hour == "08:00"
    assert ev.hour_to == "09:35"
    assert ev.href == "szczegoly_wolne/1439902"


def test_sprawdzian_z_numerem_lekcji_jak_w_bibliotece():
    (ev,) = _wpisy(SPRAWDZIAN)
    assert ev.number == 3
    assert ev.hour == "unknown"
    assert ev.hour_to == ""
    assert ev.subject == "Fizyka"
    assert ev.link == ""
    assert ev.data == {"Nauczyciel": "Kowalska Anna", "Opis": "Dzial 1"}


def test_zastepstwo_numer_z_tytulu_jak_w_bibliotece():
    (ev,) = _wpisy(ZASTEPSTWO)
    assert ev.number == 4
    assert ev.title == "Zastępstwo z Nowak Jan na lekcji nr: 4 (wychowanie fizyczne)"


def test_zgodnosc_z_biblioteka_dla_zwyklych_wpisow():
    """Dla wpisów bez godzin i linków wynik jest taki sam jak z librus-apix."""
    from librus_apix.schedule import get_schedule as z_biblioteki

    html = _html(SPRAWDZIAN, ZASTEPSTWO)
    nasze = get_schedule(_klient(html), "11", "2026")[28]
    ich = z_biblioteki(_klient(html), "11", "2026")[28]
    for a, b in zip(nasze, ich):
        assert (a.title, a.subject, a.data, a.day, a.number, a.hour, a.href) == (
            b.title, b.subject, b.data, b.day, b.number, b.hour, b.href)


async def test_64_wpis_terminarza_w_integracji():
    client = LibrusApiClient("uczen", "haslo")
    client._client = MagicMock()
    client._client.SCHEDULE_URL = "https://librus.invalid/terminarz/"
    client._client.post.return_value.text = _html(SPOTKANIE, SPRAWDZIAN, dzien=1)  # 1. dzień następnego miesiąca zawsze w przyszłości
    client._token = "token"
    wpisy = await client.async_get_schedule()

    spotkanie = next(w for w in wpisy if w["tytul"] == "Spotkanie / lekcja online")
    assert spotkanie["godzina"] == "08:55"
    assert spotkanie["godzina_do"] == "10:35"
    assert spotkanie["numer_lekcji"] == "unknown"
    assert spotkanie["przedmiot"] == ""
    assert spotkanie["link"] == "https://liblink.pl/abc"

    spr = next(w for w in wpisy if w["przedmiot"] == "Fizyka")
    assert spr["numer_lekcji"] == 3
    assert spr["godzina_do"] == ""
    assert spr["link"] == ""


def test_czujnik_terminarza_uzupelnia_nowe_klucze_dla_cache():
    from custom_components.librus_apix.sensor import LibrusTerminarzSensor

    koord = MagicMock()
    koord.data = {"terminarz": [{"data": "2026-12-01", "tytul": "sprawdzian", "godzina": "unknown"}]}
    attrs = LibrusTerminarzSensor(koord, MagicMock(entry_id="e1", options={})).extra_state_attributes
    (z,) = attrs["zdarzenia"]
    assert z["godzina_do"] == "" and z["link"] == ""
    assert z["tytul"] == "sprawdzian"
