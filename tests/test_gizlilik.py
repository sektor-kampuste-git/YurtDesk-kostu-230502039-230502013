from types import SimpleNamespace

import pytest

from yurtdesk.extract import ticket_cikar
from yurtdesk.gizlilik import maskele
from yurtdesk.llm import LLMAyarlari
from yurtdesk.rag import BM25Indeks, belgeleri_yukle, cevapla

AYARLAR = LLMAyarlari(base_url="http://sahte", api_key="x", model="sahte-model")


@pytest.mark.parametrize(
    ("metin", "beklenen"),
    [
        ("beni 0532 123 45 67'den arayın", "beni [TELEFON]'den arayın"),
        ("tel +90 (532) 123-45-67", "tel [TELEFON]"),
        ("5321234567 numaram", "[TELEFON] numaram"),
        ("TC 10000000146 olan öğrenciyim", "TC [TCKN] olan öğrenciyim"),
        ("ogrenci.adi@ornek.edu.tr yazın", "[E-POSTA] yazın"),
        ("iade: TR33 0006 1005 1978 6457 8413 26", "iade: [IBAN]"),
        ("TR330006100519786457841326", "[IBAN]"),
        ("TR33-0006-1005-1978-6457-8413-26", "[IBAN]"),
        ("0532.123.45.67 arayın", "[TELEFON] arayın"),
        ("0532/123/45/67 ya da 0532  123  4567", "[TELEFON] ya da [TELEFON]"),
        ("00905321234567", "[TELEFON]"),
        ("ev 0262 123 45 67", "ev [TELEFON]"),
        ("TC 100 000 001 46", "TC [TCKN]"),
        ("TC 100.000.001-46", "TC [TCKN]"),
    ],
)
def test_kisisel_veri_maskelenir(metin, beklenen):
    assert maskele(metin) == beklenen


@pytest.mark.parametrize(
    "metin",
    [
        "B blok 3. kat 312 numaralı oda",
        "saat 23.00-07.00 arası",
        "Madde 14, 2026 yılı, 1500 TL",
        "oda 0512",
        "05.12.2026 230 numaralı oda",
        "312 313 314 15 numaralı odalar",
    ],
)
def test_konum_ve_sayilar_bozulmaz(metin):
    assert maskele(metin) == metin


def _istemci(yanit: str):
    istekler = []

    def create(**kw):
        istekler.append(kw)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=yanit))], usage=None)

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))), istekler


def test_ticket_metni_modele_maskeli_gider():
    istemci, istekler = _istemci('{"kategori":"tesisat","oncelik":"normal","konum":{},"ozet":"Musluk akıyor"}')
    ticket_cikar("Oda 312 musluk akıyor, 0532 123 45 67", istemci, AYARLAR)
    giden = istekler[0]["messages"][1]["content"]
    assert "532" not in giden and "[TELEFON]" in giden and "312" in giden


def test_yonetmelik_sorusu_modele_maskeli_gider():
    istemci, istekler = _istemci("Yasaktır [Madde 14].")
    cevapla("Odamda kettle kullanabilir miyim? a@b.com", BM25Indeks(belgeleri_yukle("belgeler")), istemci, AYARLAR)
    giden = istekler[0]["messages"][1]["content"]
    assert "a@b.com" not in giden and "[E-POSTA]" in giden
