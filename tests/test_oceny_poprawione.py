"""Oceny poprawione: w Librusie para [ocena pierwotna, poprawa] stoi w nawiasie.

Ostatnia ocena w nawiasie jest aktualna, wcześniejsze zostały poprawione
i nie liczą się do średniej - nawet z flagą "Licz do średniej: tak".
"""

from unittest.mock import MagicMock, patch

from bs4 import BeautifulSoup
from librus_apix.grades import Grade

from custom_components.librus_apix import LibrusApiClient, _current_semester, _oceny_poprawione
from custom_components.librus_apix.sensor import _srednia_ocen

from test_oceny_niewliczane import _g, _koordynator


def _box(nr, href_id, wartosc, opis):
    return (
        f'<span id="Ocena{nr}" class="grade-box" style="background-color:#66CDAA; ">'
        f'<a class="ocena" href="/przegladaj_oceny/szczegoly/{href_id}" title="{opis}">{wartosc}</a></span>'
    )


OPIS_1 = ("Kategoria: Kartk. popr.&lt;br&gt;Data: 2026-10-07 (śr.)&lt;br&gt;Nauczyciel: Nowak Anna&lt;br&gt;"
          "Licz do średniej: tak&lt;br&gt;Waga: 1&lt;br&gt;Dodał: Nowak Anna&lt;br/&gt;")
OPIS_4 = ("Kategoria: Kartkówka&lt;br&gt;Data: 2026-11-05 (czw.)&lt;br&gt;Nauczyciel: Nowak Anna&lt;br&gt;"
          "Licz do średniej: tak&lt;br&gt;Waga: 1&lt;br&gt;Dodał: Nowak Anna&lt;br/&gt;&lt;br /&gt;"
          "Poprawa oceny: 1 (Kartk. popr.)")
OPIS_2 = ("Kategoria: Sprawdzian &lt;br&gt;Data: 2026-11-18 (śr.)&lt;br&gt;Nauczyciel: Nowak Anna&lt;br&gt;"
          "Licz do średniej: tak&lt;br&gt;Waga: 1&lt;br&gt;Dodał: Nowak Anna&lt;br/&gt;")

# Komórka z prawdziwego planu ocen (zanonimizowana): [1, 4+] i osobno 2+
KOMORKA = (
    "<td><span>[" + _box(32, 2773926, "1", OPIS_1) + _box(33, 6054592, "4+", OPIS_4) + "]</span>"
    + _box(34, 7474279, "2+", OPIS_2) + "</td>"
)


def _strona(*komorki):
    wiersze = "".join(f'<tr class="line0"><td>język angielski</td>{k}</tr>' for k in komorki)
    return f"<html><body><table>{wiersze}</table></body></html>"


def _soup(*komorki):
    return BeautifulSoup(_strona(*komorki), "lxml")


# --- Rozpoznanie nawiasów ---


def test_ocena_pierwotna_w_nawiasie_jest_poprawiona():
    assert _oceny_poprawione(_soup(KOMORKA)) == {"/przegladaj_oceny/szczegoly/2773926"}


def test_dwie_poprawy_liczy_sie_tylko_ostatnia():
    komorka = ("<td><span>[" + _box(1, 11, "1", OPIS_1) + _box(2, 12, "2", OPIS_1)
               + _box(3, 13, "4", OPIS_4) + "]</span></td>")
    assert _oceny_poprawione(_soup(komorka)) == {
        "/przegladaj_oceny/szczegoly/11", "/przegladaj_oceny/szczegoly/12"}


def test_bez_nawiasow_nic_nie_jest_poprawione():
    komorka = "<td>" + _box(1, 21, "5", OPIS_2) + _box(2, 22, "4", OPIS_2) + "</td>"
    assert _oceny_poprawione(_soup(komorka)) == set()


def test_jedna_ocena_w_nawiasie_nie_jest_poprawiona():
    komorka = "<td><span>[" + _box(1, 31, "3", OPIS_2) + "]</span></td>"
    assert _oceny_poprawione(_soup(komorka)) == set()


def test_pusta_strona():
    assert _oceny_poprawione(BeautifulSoup("<html></html>", "lxml")) == set()


# --- Pobieranie ocen: pole "poprawiona" ---


def _grade(wartosc, href_id, data, opis):
    return Grade(title="język angielski", grade=wartosc, counts=True, date=data,
                 href=f"/przegladaj_oceny/szczegoly/{href_id}", desc=opis.replace("&lt;br&gt;", "\n"),
                 semester=_current_semester(), category="Kartkówka", teacher="Nowak Anna", weight=1)


async def test_async_get_grades_oznacza_ocene_poprawiona():
    client = LibrusApiClient("u", "p")
    client._client = MagicMock()
    client._client.post.return_value.text = _strona(KOMORKA)
    client._token = "token"
    oceny = [
        _grade("1", 2773926, "2026-10-07", OPIS_1),
        _grade("4+", 6054592, "2026-11-05", OPIS_4),
        _grade("2+", 7474279, "2026-11-18", OPIS_2),
    ]
    sem = {"język angielski": oceny}
    numeric = [sem, {}] if _current_semester() == 1 else [{}, sem]
    with patch("librus_apix.grades._extract_grades_numeric", return_value=(numeric, {})), \
            patch("librus_apix.grades._extract_grades_descriptive", return_value=[{}, {}]):
        wynik = await client.async_get_grades()
    po_ocenie = {g["grade"]: g for g in wynik}
    assert po_ocenie["1"]["poprawiona"] is True
    assert po_ocenie["4+"]["poprawiona"] is False
    assert po_ocenie["2+"]["poprawiona"] is False


# --- Koordynator: ukrywanie i średnia ---


def _poprawiona(g):
    return dict(g, poprawiona=True)


OCENY = [
    _poprawiona(_g("1", data="2026-10-07")),
    _g("4+", data="2026-11-05", poprawa="1 (Kartk. popr.)"),
    _g("2+", data="2026-11-18"),
]


async def test_poprawiona_domyslnie_ukryta(hass):
    data = await _koordynator(hass, OCENY)._async_update_data()
    lista = data["oceny_wg_przedmiotu"]["język angielski"]
    assert [o["ocena"] for o in lista] == ["4+", "2+"]
    assert _srednia_ocen(lista) == 3.5


async def test_poprawiona_z_gwiazdka_przy_opcji(hass):
    data = await _koordynator(hass, OCENY, pokazuj=True)._async_update_data()
    lista = data["oceny_wg_przedmiotu"]["język angielski"]
    assert [o["ocena"] for o in lista] == ["1*", "4+", "2+"]
    assert lista[0]["liczona"] is False
    assert _srednia_ocen(lista) == 3.5


async def test_poprawiona_w_przedmiocie_bez_flagi_tak(hass):
    """Reguła #55/#58 (przedmiot bez żadnego "tak" liczy wszystko) nie przywraca poprawionej."""
    oceny = [dict(o, flaga_sredniej="") for o in OCENY]
    data = await _koordynator(hass, oceny)._async_update_data()
    lista = data["oceny_wg_przedmiotu"]["język angielski"]
    assert [o["ocena"] for o in lista] == ["4+", "2+"]


async def test_cache_bez_pola_poprawiona_jak_dotad(hass):
    """Dane z cache sprzed zmiany nie mają pola - nic nie jest ukrywane."""
    oceny = [{k: v for k, v in o.items() if k != "poprawiona"} for o in OCENY]
    data = await _koordynator(hass, oceny)._async_update_data()
    assert [o["ocena"] for o in data["oceny_wg_przedmiotu"]["język angielski"]] == ["1", "4+", "2+"]
