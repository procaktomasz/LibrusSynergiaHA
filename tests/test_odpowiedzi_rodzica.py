"""Testy oznaczania wiadomości, na które rodzic już odpowiedział."""
from types import SimpleNamespace

from custom_components.librus_apix import _oznacz_odpowiedziane, _temat_bez_prefiksow
from custom_components.librus_apix.ai_summary import _opis_wiadomosci_dla_ai


def test_temat_bez_prefiksow():
    assert _temat_bez_prefiksow("Re: Odp: FW:  Wycieczka   do muzeum.") == "wycieczka do muzeum"
    assert _temat_bez_prefiksow("Zebranie") == "zebranie"


def test_oznacz_odpowiedziane_pozniejsza_odpowiedz():
    odebrane = [
        {"title": "Wycieczka do muzeum", "date": "2026-11-20 10:00:00"},
        {"title": "Zebranie z rodzicami", "date": "2026-11-21 08:00:00"},
        {"title": "Ok", "date": "2026-11-21 09:00:00"},
    ]
    wyslane = [
        SimpleNamespace(title="Re: Wycieczka do muzeum", date="2026-11-20 18:30:00"),
        SimpleNamespace(title="Odp: Wycieczka do muzeum", date="2026-11-22 07:00:00"),
        SimpleNamespace(title="Re: Zebranie z rodzicami", date="2026-11-19 12:00:00"),  # starsza niż odebrana
        SimpleNamespace(title="Re: Ok", date="2026-11-22 10:00:00"),  # za krótki temat
    ]
    _oznacz_odpowiedziane(odebrane, wyslane)
    assert odebrane[0]["odpowiedziano"] == "2026-11-20 18:30:00"  # pierwsza późniejsza odpowiedź
    assert "odpowiedziano" not in odebrane[1]
    assert "odpowiedziano" not in odebrane[2]


def test_opis_wiadomosci_ze_statusem():
    m = {"odpowiedziano": "2026-11-20 18:30:00"}
    opis = _opis_wiadomosci_dla_ai(m, "2026-11-20", "Wychowawca", "Wycieczka", "Treść")
    assert "Temat: Wycieczka" in opis
    assert "Status: ODPOWIEDZIANO przez rodzica 2026-11-20 18:30:00" in opis
    assert "Status:" not in _opis_wiadomosci_dla_ai({}, "2026-11-20", "Wychowawca", "Wycieczka", "Treść")


async def _pobierz_wiadomosci(opcje):
    from unittest.mock import MagicMock, patch

    from custom_components.librus_apix import LibrusApiClient

    client = LibrusApiClient("user", "pass", opcje)
    client._client = MagicMock()
    client._token = "token"
    odebrana = SimpleNamespace(author="Wychowawca", title="Wycieczka do muzeum", date="2026-11-20 10:00:00",
                               href="/wiadomosci/1/5/1", unread=True, has_attachment=False)
    wyslana = SimpleNamespace(title="Re: Wycieczka do muzeum", date="2026-11-20 18:30:00")
    with patch("librus_apix.messages.get_received", MagicMock(return_value=[odebrana])), \
            patch("custom_components.librus_apix._pobierz_wyslane", MagicMock(return_value=[wyslana])) as wyslane:
        wynik = await client.async_get_messages(count=1)
    return wynik, wyslane


async def test_wyslane_pobierane_tylko_z_podsumowaniem_ai():
    """Folder "Wysłane" służy tylko AI - bez włączonego podsumowania nie ma dodatkowego zapytania."""
    wynik, wyslane = await _pobierz_wiadomosci({})
    wyslane.assert_not_called()
    assert "odpowiedziano" not in wynik[0]

    wynik, wyslane = await _pobierz_wiadomosci({"ai_summary_enabled": True})
    wyslane.assert_called_once()
    assert wynik[0]["odpowiedziano"] == "2026-11-20 18:30:00"
