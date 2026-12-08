"""Szczegoly i przedmiot wpisow terminarza (#53) - dane fikcyjne w formacie z Librusa."""

from librus_apix.schedule import _parse_title_into_pairs

from custom_components.librus_apix.__init__ import (
    LibrusApiClient,
    _przedmiot_zdarzenia,
    _szczegoly_zdarzenia,
)
from custom_components.librus_apix.sensor import LibrusDataUpdateCoordinator
from test_plan_fuzja import _klient_planu, _lekcja


def test_wpis_bez_opisu_nie_ma_unknown():
    """Domyslny tytul biblioteki ("Nauczyciel: unknown<br />Opis: unknown") daje puste szczegoly."""
    dane = _parse_title_into_pairs("Nauczyciel: unknown<br />Opis: unknown")
    assert _szczegoly_zdarzenia(dane) == {}


def test_wpis_z_nauczycielem_i_opisem_bez_zmian():
    dane = {"Nauczyciel": "Nowak Jan", "Opis": "Dzial 1", "Data dodania": "2026-10-19 14:37:53"}
    assert _szczegoly_zdarzenia(dane) == dane


def test_nauczyciel_bez_opisu_i_opis_bez_nauczyciela():
    assert _szczegoly_zdarzenia({"Nauczyciel": "Nowak Jan", "Opis": "unknown"}) == {"Nauczyciel": "Nowak Jan"}
    assert _szczegoly_zdarzenia({"Nauczyciel": "unknown", "Opis": "Dzial 2"}) == {"Opis": "Dzial 2"}


def test_wieloliniowy_opis_zachowany():
    """Linia opisu bez dwukropka ("unknown") i linia "klucz: wartosc" dopisuja sie do opisu."""
    dane = _parse_title_into_pairs("Nauczyciel: Nowak Jan<br />Opis: Materialy<br />Olowek, kredki<br />Str: 86")
    assert _szczegoly_zdarzenia(dane) == {"Nauczyciel": "Nowak Jan", "Opis": "Materialy\nOlowek, kredki\nStr: 86"}


def test_brak_danych():
    assert _szczegoly_zdarzenia(None) == {}
    assert _szczegoly_zdarzenia({}) == {}


def test_przedmiot_zastepstwa_z_tytulu_a_reszta_bez_zmian():
    tytul = "Zastępstwo z Nowak Jan na lekcji nr: 4 (wychowanie fizyczne)"
    assert _przedmiot_zdarzenia(tytul, tytul) == "wychowanie fizyczne"
    assert _przedmiot_zdarzenia(tytul.replace("nr: 4", "nr 4"), tytul.replace("nr: 4", "nr 4")) == "wychowanie fizyczne"
    # dni wolne: nazwa swieta w przedmiocie zostaje
    assert _przedmiot_zdarzenia("Przerwa swiateczna: SP", "Przerwa swiateczna: SP") == "Przerwa swiateczna: SP"
    assert _przedmiot_zdarzenia("Fizyka", "sprawdzian") == "Fizyka"
    assert _przedmiot_zdarzenia(None, None) == ""


async def test_zastepstwo_trafia_na_lekcje_z_numeru(hass):
    """Zastepstwo z przedmiotem wyciagnietym z tytulu dopasowuje sie do lekcji w planie."""
    plan = [{"dzien_tygodnia": "Środa", "data": "2026-10-21", "lekcje": [
        dict(_lekcja(1, "08:00", "08:45"), przedmiot="Język polski", data="2026-10-21"),
        dict(_lekcja(2, "08:55", "09:40"), przedmiot="Biologia", data="2026-10-21"),
        dict(_lekcja(3, "09:50", "10:35"), przedmiot="Historia", data="2026-10-21"),
    ]}]
    tytul = "Zastępstwo z Nowak Jan na lekcji nr: 2 (Biologia)"
    terminarz = [{"data": "2026-10-21", "tydzien": "Środa", "tytul": tytul, "rodzaj": "zastepstwo",
                  "przedmiot": "Biologia", "godzina": "unknown", "numer_lekcji": 2, "szczegoly": {}, "href": ""}]
    data = await LibrusDataUpdateCoordinator(hass, _klient_planu(plan, terminarz))._async_update_data()
    lekcje = data["plan_lekcji"][0]["lekcje"]
    assert [l["numer"] for l in lekcje] == [1, 2, 3]
    assert lekcje[1]["zdarzenie"] == tytul
    assert lekcje[0]["zdarzenie"] is None


_HTML = """
<html><body><div class="kalendarz-dzien"><div class="kalendarz-numer-dnia">28</div>
<table>
<tr><td>Zastępstwo z Nowak Jan na lekcji nr: 4 (wychowanie fizyczne)</td></tr>
<tr><td title="Nauczyciel: Kowalska Anna<br />Opis: Dzial 1" onclick="location.href='/terminarz/szczegoly/7'"><span>Fizyka</span><br />sprawdzian</td></tr>
</table></div></body></html>
"""


async def test_terminarz_z_prawdziwym_parserem_biblioteki():
    """Wpis zastepstwa z HTML-a Librusa: bez "unknown\\nOpis" i bez powtorzonego tytulu."""
    from unittest.mock import MagicMock

    from custom_components.librus_apix import LibrusApiClient

    client = LibrusApiClient("uczen", "haslo")
    client._client = MagicMock()
    client._client.SCHEDULE_URL = "https://librus.invalid/terminarz/"
    client._client.post.return_value.text = _HTML
    client._token = "token"
    wpisy = await client.async_get_schedule()

    zast = next(w for w in wpisy if w["rodzaj"] == "zastepstwo")
    assert zast["tytul"] == "Zastępstwo z Nowak Jan na lekcji nr: 4 (wychowanie fizyczne)"
    assert zast["przedmiot"] == "wychowanie fizyczne"
    assert zast["numer_lekcji"] == 4
    assert zast["szczegoly"] == {}

    spr = next(w for w in wpisy if w["rodzaj"] == "sprawdzian")
    assert spr["przedmiot"] == "Fizyka"
    assert spr["szczegoly"] == {"Nauczyciel": "Kowalska Anna", "Opis": "Dzial 1"}


def test_wpis_z_dawnym_przedmiotem_nie_jest_nowym_zdarzeniem():
    """Po aktualizacji klucz zastepstwa sie zmienia: znane wpisy nie wysylaja zdarzenia ponownie."""
    from unittest.mock import MagicMock

    client = MagicMock(spec=LibrusApiClient)
    client.username = "u"
    client.options = {}
    coord = LibrusDataUpdateCoordinator(MagicMock(), client)
    coord.hass = MagicMock()
    t1 = "Zastępstwo z Nowak Jan na lekcji nr: 4 (wychowanie fizyczne)"
    t2 = "Zastępstwo z Nowak Jan na lekcji nr: 5 (Biologia)"
    coord._seen_schedule_ids.add(("2026-12-23", t1, t1))  # przedmiot == tytul
    coord._seen_schedule_ids.add(("2026-12-23", t2, ""))  # wersja z pustym przedmiotem
    coord._seen_schedule_ids.add(("2026-12-24", "Przerwa swiateczna: SP", "Przerwa swiateczna: SP"))

    wpisy = [
        {"data": "2026-12-23", "tytul": t1, "przedmiot": "wychowanie fizyczne", "godzina": "unknown"},
        {"data": "2026-12-23", "tytul": t2, "przedmiot": "Biologia", "godzina": "unknown"},
        {"data": "2026-12-24", "tytul": "Przerwa swiateczna: SP", "przedmiot": "Przerwa swiateczna: SP", "godzina": "unknown"},
        {"data": "2026-12-25", "tytul": "Nowy wpis", "przedmiot": "", "godzina": "unknown"},
    ]
    coord._fire_schedule_events(wpisy, "Jan")
    assert coord.hass.bus.async_fire.call_count == 1
    assert coord.hass.bus.async_fire.call_args.args[1]["tytul"] == "Nowy wpis"

    coord.hass.bus.async_fire.reset_mock()
    coord._fire_schedule_events(wpisy, "Jan")  # drugi cykl: nic nowego
    coord.hass.bus.async_fire.assert_not_called()


def test_zdarzenie_terminarza_ze_szczegolami():
    """Zdarzenie nowego wpisu niesie rodzaj, flage sprawdzianu, nauczyciela i opis."""
    from unittest.mock import MagicMock

    client = MagicMock(spec=LibrusApiClient)
    client.username = "u"
    client.options = {}
    coord = LibrusDataUpdateCoordinator(MagicMock(), client)
    coord.hass = MagicMock()

    wpisy = [
        {
            "data": "2026-12-09", "tytul": "Sprawdzian", "przedmiot": "matematyka",
            "godzina": "unknown", "rodzaj": "sprawdzian", "numer_lekcji": 5,
            "szczegoly": {"Nauczyciel": "Kowalska Anna", "Opis": "Uklady rownan"},
            "href": "szczegoly/1",
        },
        {
            "data": "2026-12-09", "tytul": "Nauczyciel: Nowak Jan", "przedmiot": "Nieobecność:",
            "godzina": "08:00", "rodzaj": "nieobecnosc_nauczyciela", "numer_lekcji": "unknown",
            "szczegoly": {}, "href": "szczegoly_wolne/2",
        },
        # Wpis bez nowych pol (np. ze starego cache) - wartosci domyslne
        {"data": "2026-12-10", "tytul": "Kartkówka", "przedmiot": "biologia", "godzina": "unknown"},
    ]
    coord._fire_schedule_events(wpisy, "Jan")
    zdarzenia = [c.args[1] for c in coord.hass.bus.async_fire.call_args_list]
    assert len(zdarzenia) == 3

    spr, nieob, kartk = zdarzenia
    assert spr["rodzaj"] == "sprawdzian"
    assert spr["sprawdzian"] is True
    assert spr["numer_lekcji"] == 5
    assert spr["nauczyciel"] == "Kowalska Anna"
    assert spr["opis"] == "Uklady rownan"
    assert spr["href"] == "szczegoly/1"
    # Dotychczasowe pola bez zmian
    assert spr["uczen"] == "Jan" and spr["tytul"] == "Sprawdzian" and spr["przedmiot"] == "matematyka"

    assert nieob["rodzaj"] == "nieobecnosc_nauczyciela"
    assert nieob["sprawdzian"] is False
    assert nieob["nauczyciel"] == "" and nieob["opis"] == ""

    assert kartk["rodzaj"] == "wydarzenie"
    assert kartk["sprawdzian"] is True  # rozpoznany po tytule
    assert kartk["numer_lekcji"] is None and kartk["href"] == ""
