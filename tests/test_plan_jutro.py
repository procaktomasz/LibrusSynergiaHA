"""Testy tagu {plan_jutro} w promptach AI."""
from datetime import date, timedelta

from custom_components.librus_apix.ai_summary import _format_plan_next, _substitute_prompt_tags


def _dzien(d, nazwa, lekcje):
    return {"data": d.isoformat(), "dzien_tygodnia": nazwa, "lekcje": lekcje}


def _lekcja(od, do, przedmiot, **kw):
    return {"godzina_od": od, "godzina_do": do, "przedmiot": przedmiot, "sala": kw.pop("sala", ""), **kw}


def test_plan_jutro_pomija_dzis_i_dni_bez_lekcji():
    """Dzisiejszy dzień i dni bez lekcji (weekend) są pomijane."""
    dzis = date.today()
    dane = {"plan_lekcji": [
        _dzien(dzis, "Dziś", [_lekcja("08:00", "08:45", "Historia")]),
        _dzien(dzis + timedelta(days=1), "Sobota", []),
        _dzien(dzis + timedelta(days=2), "Niedziela", []),
        _dzien(dzis + timedelta(days=3), "Poniedziałek", [_lekcja("08:00", "08:45", "Matematyka", sala="12")]),
    ]}
    wynik = _format_plan_next(dane)
    assert "Poniedziałek" in wynik
    assert "(za 3 dni)" in wynik
    assert "Matematyka, 12" in wynik
    assert "Historia" not in wynik


def test_plan_jutro_oznaczenia_i_kolejnosc():
    """Lekcje są posortowane po godzinie i mają oznaczenia zmian."""
    jutro = date.today() + timedelta(days=1)
    dane = {"plan_lekcji": [_dzien(jutro, "Wtorek", [
        _lekcja("09:50", "10:35", "Fizyka", zastepstwo=True),
        _lekcja("08:00", "08:45", "Chemia", odwolana=True),
        _lekcja("14:00", "14:45", "Chór", dzd=True),
    ])]}
    wynik = _format_plan_next(dane)
    assert "(jutro)" in wynik
    assert wynik.index("Chemia") < wynik.index("Fizyka") < wynik.index("Chór")
    assert "Chemia [ODWOŁANA]" in wynik
    assert "Fizyka [zastępstwo]" in wynik
    assert "Chór [zajęcia dodatkowe]" in wynik


def test_plan_jutro_brak_planu():
    assert _format_plan_next({}) == "Brak lekcji w planie na najbliższe dni"


def test_substitute_prompt_tags_plan_jutro():
    jutro = date.today() + timedelta(days=1)
    dane = {"plan_lekcji": [_dzien(jutro, "Środa", [_lekcja("08:00", "08:45", "Biologia")])]}
    wynik = _substitute_prompt_tags("Plan: {plan_jutro}", dane, date.today().isoformat(), "Ola")
    assert "{plan_jutro}" not in wynik
    assert "Biologia" in wynik
