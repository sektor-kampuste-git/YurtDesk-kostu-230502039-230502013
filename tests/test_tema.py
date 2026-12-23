from datetime import UTC, datetime, timedelta

import pytest

from sayfalar.tema import adimlar_html, bas_harf, gecen_sure, gecikti_mi, plaka_html, talep_html
from yurtdesk.depo import Durum
from yurtdesk.schema import Kategori, Konum, Oncelik, Ticket

SIMDI = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def _ticket(**degisen) -> Ticket:
    alanlar = {"kategori": "tesisat", "oncelik": "normal", "konum": {}, "ozet": "Musluk akıyor", "gerekce": None}
    return Ticket.model_validate(alanlar | degisen)


@pytest.mark.parametrize(
    ("konum", "buyuk", "kucuk"),
    [
        (Konum(blok="B", kat=3, oda="312"), "B 312", "3. kat"),
        (Konum(oda="312"), "312", "oda"),
        (Konum(blok="C", kat=2), "C", "2. kat"),
        (Konum(blok="A"), "A", "blok"),
        (Konum(kat=0), "0", "zemin kat"),
        (Konum(kat=4), "4", "kat"),
    ],
)
def test_plaka_bilinen_konumu_gosterir(konum, buyuk, kucuk):
    html = plaka_html(konum)
    assert f">{buyuk}<" in html and f">{kucuk}<" in html
    assert "yd-plaka-bos" not in html


def test_plaka_konum_yoksa_bos_plaka():
    html = plaka_html(Konum())
    assert "yd-plaka-bos" in html and "konum yok" in html


def test_ogrenci_metni_html_olarak_calismaz():
    html = talep_html(_ticket(ozet='<img src=x onerror="alert(1)">'), "az önce")
    assert "<img" not in html and "&lt;img" in html


@pytest.mark.parametrize(
    ("fark", "beklenen"),
    [
        (timedelta(seconds=20), "az önce"),
        (timedelta(seconds=-5), "az önce"),  # veritabanı saati biraz ileriyse
        (timedelta(minutes=42), "42 dakika önce"),
        (timedelta(hours=3, minutes=50), "3 saat önce"),
        (timedelta(days=2, hours=5), "2 gün önce"),
    ],
)
def test_gecen_sure(fark, beklenen):
    assert gecen_sure(SIMDI - fark, SIMDI) == beklenen


@pytest.mark.parametrize(
    ("oncelik", "durum", "dakika", "beklenen"),
    [
        (Oncelik.ACIL, Durum.BEKLEMEDE, 61, True),
        (Oncelik.ACIL, Durum.ONAYLANDI, 61, True),
        (Oncelik.ACIL, Durum.BEKLEMEDE, 59, False),
        (Oncelik.ACIL, Durum.COZULDU, 600, False),
        (Oncelik.NORMAL, Durum.BEKLEMEDE, 600, False),
    ],
)
def test_acil_talep_bir_saati_asinca_gecikmis_sayilir(oncelik, durum, dakika, beklenen):
    assert gecikti_mi(oncelik, durum, SIMDI - timedelta(minutes=dakika), SIMDI) is beklenen


def test_bas_harf_turkce():
    assert bas_harf("internet") == "İnternet"
    assert [bas_harf(k.value) for k in Kategori][-1] == "Diğer"


@pytest.mark.parametrize(
    ("durum", "tamamlanan", "etiketler"),
    [
        (Durum.BEKLEMEDE, 1, ["Gönderildi", "Onaylandı", "Çözüldü"]),
        (Durum.ONAYLANDI, 2, ["Gönderildi", "Onaylandı", "Çözüldü"]),
        (Durum.COZULDU, 3, ["Gönderildi", "Onaylandı", "Çözüldü"]),
        (Durum.REDDEDILDI, 2, ["Gönderildi", "Reddedildi"]),
    ],
)
def test_adimlar_durumu_yansitir(durum, tamamlanan, etiketler):
    html = adimlar_html(durum)
    assert html.count('class="tamam') == tamamlanan
    assert html.count("<li") == len(etiketler) and all(e in html for e in etiketler)
    assert html.count('aria-current="step"') == 1


def test_moduller_yeniden_yuklenince_acil_taninir():
    # Streamlit kod değişince modülleri yeniden yükler; önbellekteki depo eski Enum sınıfını döndürmeye devam eder.
    from enum import Enum

    class EskiOncelik(str, Enum):
        ACIL = "acil"

    class EskiDurum(str, Enum):
        BEKLEMEDE = "beklemede"
        REDDEDILDI = "reddedildi"

    t = _ticket().model_copy(update={"oncelik": EskiOncelik.ACIL})
    assert "yd-acil" in talep_html(t)
    assert gecikti_mi(EskiOncelik.ACIL, EskiDurum.BEKLEMEDE, SIMDI - timedelta(hours=2), SIMDI)
    assert "Reddedildi" in adimlar_html(EskiDurum.REDDEDILDI)


def test_cevap_duz_metin_cizilir():
    """Model cevabı Markdown/HTML olarak yorumlanmaz: gizlenen bağlantı tıklanamaz, resim yüklenmez."""
    from sayfalar.tema import cevap_html

    html = cevap_html("[tıkla](//sahte.example) ![x](//s.example/i) <a href='//s'>a</a> &#104;ttp [Madde 14]")
    assert "<a" not in html and "<img" not in html and "&amp;#104;" in html
    assert "[tıkla](//sahte.example)" in html and "[Madde 14]" in html
