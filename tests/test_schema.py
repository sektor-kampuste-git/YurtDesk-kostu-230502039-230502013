import pytest
from pydantic import ValidationError

from yurtdesk.schema import Kategori, Oncelik, Ticket


def gecerli(**degisiklik):
    veri = {
        "kategori": "tesisat",
        "oncelik": "normal",
        "konum": {"blok": "B", "kat": 3, "oda": "312"},
        "ozet": "Banyodaki musluk sabahtan beri akıyor.",
        "gerekce": "Su israfı var ama güvenlik riski yok.",
    }
    veri.update(degisiklik)
    return veri


def test_gecerli_ticket():
    t = Ticket.model_validate(gecerli())
    assert t.kategori is Kategori.TESISAT
    assert t.oncelik is Oncelik.NORMAL
    assert t.konum.oda == "312"


@pytest.mark.parametrize(
    ("ham", "beklenen"),
    [
        ("GÜRÜLTÜ", Kategori.GURULTU),
        ("gurultu", Kategori.GURULTU),
        ("DİĞER", Kategori.DIGER),
        ("diger", Kategori.DIGER),
    ],
)
def test_kategori_normalize(ham, beklenen):
    assert Ticket.model_validate(gecerli(kategori=ham)).kategori is beklenen


@pytest.mark.parametrize(
    ("ham", "beklenen"), [("ACIL", Oncelik.ACIL), ("Düşük", Oncelik.DUSUK), ("dusuk", Oncelik.DUSUK)]
)
def test_oncelik_normalize(ham, beklenen):
    assert Ticket.model_validate(gecerli(oncelik=ham)).oncelik is beklenen


def test_bilinmeyen_kategori_reddedilir():
    with pytest.raises(ValidationError):
        Ticket.model_validate(gecerli(kategori="asansör"))


def test_acil_gerekcesiz_reddedilir():
    with pytest.raises(ValidationError, match="gerekçe zorunludur"):
        Ticket.model_validate(gecerli(oncelik="acil", gerekce=None))


def test_acil_bos_gerekce_de_reddedilir():
    with pytest.raises(ValidationError):
        Ticket.model_validate(gecerli(oncelik="acil", gerekce="   "))


def test_blok_normalize():
    t = Ticket.model_validate(gecerli(konum={"blok": "b blok", "kat": None, "oda": None}))
    assert t.konum.blok == "B"


@pytest.mark.parametrize("oda", ["3A", "oda 12", "12345", "-1"])
def test_gecersiz_oda_reddedilir(oda):
    with pytest.raises(ValidationError):
        Ticket.model_validate(gecerli(konum={"oda": oda}))


def test_kat_araligi():
    with pytest.raises(ValidationError):
        Ticket.model_validate(gecerli(konum={"kat": 99}))


def test_konum_bos_olabilir():
    t = Ticket.model_validate(gecerli(konum={"blok": None, "kat": None, "oda": None}))
    assert t.konum.blok is None and t.konum.oda is None
