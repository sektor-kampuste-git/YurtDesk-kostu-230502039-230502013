import pytest

from yurtdesk.kural import KURAL_MODEL_ADI, kural_ile_cikar
from yurtdesk.schema import Kategori, Oncelik


@pytest.mark.parametrize(
    ("metin", "kategori", "oncelik"),
    [
        ("B blok 3. kat banyoda musluk sabahtan beri akıyor", Kategori.TESISAT, Oncelik.NORMAL),
        ("312 numaralı odada prizden kıvılcım çıktı, yanık kokusu var!!", Kategori.ELEKTRIK, Oncelik.ACIL),
        ("wifi yine yok ya, A blokta kimse bağlanamıyor", Kategori.INTERNET, Oncelik.NORMAL),
        ("koridordaki lamba yanıp sönüyor", Kategori.ELEKTRIK, Oncelik.DUSUK),
        ("üst kattan gece 2'de yüksek sesle müzik geliyor", Kategori.GURULTU, Oncelik.DUSUK),
        ("ACİL!!! çöp kutusu dolmuş", Kategori.TEMIZLIK, Oncelik.DUSUK),  # "acil" demek önceliği yükseltmez
        ("odayı su bastı, halı sırılsıklam", Kategori.TESISAT, Oncelik.ACIL),
        ("dolabımın kapağı kırıldı", Kategori.DIGER, Oncelik.NORMAL),
    ],
)
def test_kategori_ve_oncelik(metin, kategori, oncelik):
    s = kural_ile_cikar(metin)
    assert s.ticket.kategori is kategori
    assert s.ticket.oncelik is oncelik


def test_konum_ayiklama():
    k = kural_ile_cikar("C blok 2. kat 214 numaralı odada kalorifer yanmıyor").ticket.konum
    assert (k.blok, k.kat, k.oda) == ("C", 2, "214")


def test_zemin_kat_ve_oda_no():
    k = kural_ile_cikar("zemin kattaki oda no 5 lavabo tıkalı").ticket.konum
    assert k.kat == 0 and k.oda == "5"


def test_konum_yoksa_tahmin_edilmez():
    k = kural_ile_cikar("internet çok yavaş").ticket.konum
    assert (k.blok, k.kat, k.oda) == (None, None, None)


def test_kat_numarasi_oda_sanilmaz():
    k = kural_ile_cikar("3. kat tuvaletinde sifon bozuk").ticket.konum
    assert k.kat == 3 and k.oda is None


def test_sonuc_meta_bilgisi():
    s = kural_ile_cikar("musluk akıyor")
    assert s.model == KURAL_MODEL_ADI
    assert s.maliyet_usd == 0 and s.girdi_token == 0
    assert 5 <= len(s.ticket.ozet) <= 200


def test_acil_gerekce_dolu():
    s = kural_ile_cikar("koridorda gaz kokusu var")
    assert s.ticket.oncelik is Oncelik.ACIL and s.ticket.gerekce
