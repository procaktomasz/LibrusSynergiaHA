"""Testy zalacznikow wiadomosci (#69) - fikcyjne dane."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from custom_components.librus_apix.zalaczniki import (
    download_attachment, fetch_message_attachments, filename_from_headers,
    parse_attachments, safe_filename,
)

HTML = """
<table><tr><td class="left">Pliki:</td></tr>
<tr><td><img src="/assets/img/filetype_icons/pdf.png"> Mapy testowe.pdf</td>
<td><img src="/images/x.png" onclick='otworz_w_nowym_oknie("\\/wiadomosci\\/pobierz_zalacznik\\/1234567\\/87654321", "o1", 600, 400)'></td></tr>
<tr><td><img src="/a.png"> Zgoda.docx</td>
<td><img src="/images/x.png" onclick='otworz_w_nowym_oknie("/wiadomosci/pobierz_zalacznik/1234567/87654322", "o1", 600, 400)'></td></tr></table>
"""


def test_parse_lista():
    zal = parse_attachments(HTML)
    assert zal == [
        {"id": "87654321", "nazwa": "Mapy testowe.pdf", "id_wiadomosci": "1234567"},
        {"id": "87654322", "nazwa": "Zgoda.docx", "id_wiadomosci": "1234567"},
    ]


def test_parse_bez_zalacznikow():
    assert parse_attachments("<html><body>nic</body></html>") == []
    assert parse_attachments("") == []


def test_fetch_uzywa_adresu_wiadomosci():
    client = MagicMock(MESSAGE_URL="https://x/wiadomosci/1/5")
    client.get.return_value = SimpleNamespace(text=HTML)
    assert len(fetch_message_attachments(client, "1234567")) == 2
    client.get.assert_called_once_with("https://x/wiadomosci/1/5/1234567")


@pytest.mark.parametrize("nazwa,oczekiwana", [
    ("../../etc/passwd", "passwd"),
    ("a\\b\\c.pdf", "c.pdf"),
    ("Zgoda ucznia (1).pdf", "Zgoda ucznia (1).pdf"),
    ("..", "zalacznik"),
    ("", "zalacznik"),
])
def test_safe_filename(nazwa, oczekiwana):
    assert safe_filename(nazwa) == oczekiwana


def test_filename_z_naglowka():
    assert filename_from_headers({"content-disposition": 'attachment; filename="plik.pdf"'}) == "plik.pdf"
    assert filename_from_headers({"content-disposition": "attachment; filename*=UTF-8''za%C5%82.pdf"}) == "zał.pdf"
    assert filename_from_headers({}) is None


def _odp(content=b"%PDF-1.4", status=200, ct="application/pdf", cd=None):
    h = {"content-type": ct}
    if cd:
        h["content-disposition"] = cd
    return SimpleNamespace(content=content, status_code=status, headers=h, url="https://x/plik")


def _client(odp):
    return MagicMock(BASE_URL="https://x", get=MagicMock(return_value=odp))


def test_pobranie_zapisuje_plik(tmp_path):
    c = _client(_odp(cd='attachment; filename="mapy.pdf"'))
    w = download_attachment(c, "1234567", "87654321", str(tmp_path / "librus"))
    assert (tmp_path / "librus" / "mapy.pdf").read_bytes() == b"%PDF-1.4"
    assert w["nazwa"] == "mapy.pdf" and w["rozmiar"] == 8
    c.get.assert_called_once_with("https://x/wiadomosci/pobierz_zalacznik/1234567/87654321")


def test_pobranie_nazwa_z_listy_gdy_brak_naglowka(tmp_path):
    w = download_attachment(_client(_odp()), "1", "2", str(tmp_path), nazwa_z_listy="../x.pdf")
    assert w["nazwa"] == "x.pdf"


def test_pobranie_odrzuca_html_i_bledy(tmp_path):
    with pytest.raises(RuntimeError):
        download_attachment(_client(_odp(b"<html>logowanie</html>", ct="text/html")), "1", "2", str(tmp_path))
    with pytest.raises(RuntimeError):
        download_attachment(_client(_odp(status=404)), "1", "2", str(tmp_path))
    assert list(tmp_path.iterdir()) == []


def test_pobranie_odrzuca_nieliczbowe_id(tmp_path):
    with pytest.raises(ValueError):
        download_attachment(_client(_odp()), "1/../2", "3", str(tmp_path))


def test_pobranie_przez_strone_posrednia_getfile(tmp_path):
    posrednia = SimpleNamespace(
        content=b"<html>Pobieranie plikow</html>", status_code=200,
        headers={"content-type": "text/html; charset=utf-8"},
        url="https://sandbox.example/GetFile/TOKEN123")
    plik = _odp(b"%PDF-1.4", cd='attachment; filename="mapy.pdf"')
    c = MagicMock(BASE_URL="https://x", get=MagicMock(side_effect=[posrednia, plik]))
    w = download_attachment(c, "1", "2", str(tmp_path))
    assert (tmp_path / "mapy.pdf").read_bytes() == b"%PDF-1.4"
    assert c.get.call_args_list[1].args[0] == "https://sandbox.example/GetFile/TOKEN123/get"
    assert w["nazwa"] == "mapy.pdf"


def test_pobranie_nie_nadpisuje_innego_pliku(tmp_path):
    (tmp_path / "mapy.pdf").write_bytes(b"stary plik")
    (tmp_path / "mapy_1.pdf").write_bytes(b"inny plik")
    w = download_attachment(
        _client(_odp(b"%PDF-nowy", cd='attachment; filename="mapy.pdf"')), "1", "2", str(tmp_path))
    assert (tmp_path / "mapy.pdf").read_bytes() == b"stary plik"
    assert (tmp_path / "mapy_1.pdf").read_bytes() == b"inny plik"
    assert (tmp_path / "mapy_2.pdf").read_bytes() == b"%PDF-nowy"
    assert w["nazwa"] == "mapy_2.pdf"
    assert w["sciezka"] == str(tmp_path / "mapy_2.pdf")


def test_ponowne_pobranie_tego_samego_pliku_bez_kopii(tmp_path):
    (tmp_path / "mapy.pdf").write_bytes(b"%PDF-1.4")
    w = download_attachment(
        _client(_odp(cd='attachment; filename="mapy.pdf"')), "1", "2", str(tmp_path))
    assert w["nazwa"] == "mapy.pdf"
    assert sorted(p.name for p in tmp_path.iterdir()) == ["mapy.pdf"]


def test_pobranie_bez_rozszerzenia_dostaje_sufiks(tmp_path):
    (tmp_path / "zalacznik_2").write_bytes(b"stary")
    w = download_attachment(_client(_odp(b"nowy")), "1", "2", str(tmp_path))
    assert w["nazwa"] == "zalacznik_2_1"
