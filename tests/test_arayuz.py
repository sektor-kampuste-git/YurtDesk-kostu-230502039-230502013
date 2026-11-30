"""Streamlit sayfalarının başsız (headless) testleri: AppTest ile gerçek betikler çalıştırılır.

LLM ayarı bilerek silinir; sayfalar çevrimdışı modda (kural tabanlı) çalışır, ağ kullanılmaz.
"""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from yurtdesk.depo import Durum, SqliteDeposu

KOK = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def ortam(tmp_path, monkeypatch):
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL", "DATABASE_URL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("yurtdesk.ayarlar.load_dotenv", lambda: None)
    monkeypatch.setenv("YURTDESK_SQLITE_YOLU", str(tmp_path / "ui.db"))
    monkeypatch.setenv("GOREVLI_SIFRESI", "test-sifresi")
    # Önbellekli kaynaklar testler arasında taşınmasın.
    import streamlit as st

    st.cache_resource.clear()
    # AppTest'te istemci IP'si bilinmiyor (ortak kova). Ardışık test denemeleri kovaya takılmasın diye aralık 0;
    # kovanın kendisi test_ayarlar.py'de ve aşağıdaki özel testte doğrulanır.
    from yurtdesk.ayarlar import GirisKoruyucu

    class TestKoruyucu(GirisKoruyucu):
        def __init__(self):
            super().__init__(kova_araligi_sn=0)

    monkeypatch.setattr("sayfalar.ortak.GirisKoruyucu", TestKoruyucu)
    yield tmp_path / "ui.db"


def _calistir(yol: str) -> AppTest:
    at = AppTest.from_file(str(KOK / yol), default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def _buton(at: AppTest, etiket: str):
    return next(b for b in at.button if b.label == etiket)


def test_ogrenci_akisi_kaydeder(ortam):
    at = _calistir("sayfalar/ogrenci.py")
    assert any("Çevrimdışı mod" in c.value for c in at.caption)
    at.text_area[0].set_value("312 numaralı odada prizden kıvılcım çıktı").run()
    _buton(at, "Analiz et").click().run()
    assert not at.exception
    onizleme = " ".join(md.value for md in at.markdown)
    assert "elektrik" in onizleme and "🔴 acil" in onizleme
    _buton(at, "Doğru, gönder").click().run()
    assert not at.exception

    kayitlar = SqliteDeposu(ortam).listele()
    assert len(kayitlar) == 1 and kayitlar[0].metin == "312 numaralı odada prizden kıvılcım çıktı"
    assert at.session_state.gonderilen_idler == [kayitlar[0].id]


def test_ogrenci_kisa_girdi_uyarir():
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("abc").run()
    _buton(at, "Analiz et").click().run()
    assert any("birkaç kelime" in w.value for w in at.warning)


def test_ogrenci_hiz_siniri():
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("musluk akıyor banyoda").run()
    for _ in range(6):
        _buton(at, "Analiz et").click().run()
    assert any("Çok sık istek" in w.value for w in at.warning)


def test_yonetmelik_cikarimsal_cevap():
    at = _calistir("sayfalar/yonetmelik.py")
    at.chat_input[0].set_value("Ziyaretçiler saat kaça kadar kabul ediliyor?").run()
    assert not at.exception
    assert any("Madde 11" in e.label for e in at.expander)


def test_yonetmelik_ilgisiz_soru():
    at = _calistir("sayfalar/yonetmelik.py")
    at.chat_input[0].set_value("Bitcoin almalı mıyım?").run()
    assert any("bulamadım" in md.value for md in at.markdown)


def test_gorevli_sifre_ve_karar(ortam):
    from yurtdesk.kural import kural_ile_cikar

    depo = SqliteDeposu(ortam)
    talep_id = depo.ekle("koridorda lamba titriyor", kural_ile_cikar("koridorda lamba titriyor"))

    at = _calistir("sayfalar/gorevli.py")
    at.text_input[0].set_value("yanlış")
    at.button[0].click().run()
    assert any("hatalı" in e.value for e in at.error)

    at.text_input[0].set_value("test-sifresi")
    at.button[0].click().run()
    assert not at.exception
    assert at.session_state.gorevli_girisi is True
    assert any(m.label == "Bekleyen" and m.value == "1" for m in at.metric)
    # Tablo seçimi AppTest'te desteklenmediği için kararı doğrudan depoda doğrularız.
    depo.guncelle(talep_id, ticket=depo.getir(talep_id).ticket, durum=Durum.COZULDU, gorevli_notu="değişti")
    at.run()
    assert any(m.label == "Çözülen" and m.value == "1" for m in at.metric)


def test_gorevli_sifre_tanimsizsa_kapali(monkeypatch):
    monkeypatch.delenv("GOREVLI_SIFRESI")
    at = _calistir("sayfalar/gorevli.py")
    assert any("Panel kapalı" in e.value for e in at.error)


def test_veritabani_baglanamazsa_anlasilir_hata(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://kimse@127.0.0.1:1/yok")
    at = AppTest.from_file(str(KOK / "sayfalar/gorevli.py"), default_timeout=30)
    at.session_state.gorevli_girisi = True
    at.run()
    assert not at.exception
    assert any("Veritabanına bağlanılamadı" in e.value for e in at.error)


def test_gorevli_bilinmeyen_ip_ortak_kovadan_gecer(monkeypatch):
    # Gerçek kova (2 sn'de 1 deneme): art arda ikinci deneme "yoğun" uyarısı alır, şifre kontrol edilmez.
    from yurtdesk.ayarlar import GirisKoruyucu

    monkeypatch.setattr("sayfalar.ortak.GirisKoruyucu", GirisKoruyucu)
    at = _calistir("sayfalar/gorevli.py")
    at.text_input[0].set_value("yanlış")
    at.button[0].click().run()
    assert any("Şifre hatalı" in e.value for e in at.error)
    at.text_input[0].set_value("test-sifresi")
    at.button[0].click().run()
    assert any("yoğun" in w.value for w in at.warning)
    assert "gorevli_girisi" not in at.session_state


def test_gorevli_bilinmeyen_ip_kilitlenmez():
    # Kova aralığı 0 iken (fixture) çok sayıda hatalı denemeden sonra bile doğru şifre kabul edilir.
    at = _calistir("sayfalar/gorevli.py")
    for _ in range(8):
        at.text_input[0].set_value("yanlış")
        at.button[0].click().run()
    at.text_input[0].set_value("test-sifresi")
    at.button[0].click().run()
    assert at.session_state.gorevli_girisi is True


def test_gorevli_basarili_giris_sayaci_sifirlar():
    at = _calistir("sayfalar/gorevli.py")
    for _ in range(4):
        at.text_input[0].set_value("yanlış")
        at.button[0].click().run()
    at.text_input[0].set_value("test-sifresi")
    at.button[0].click().run()
    assert at.session_state.gorevli_girisi is True
    # Başarılı girişten sonra aynı istemci yeniden 5 hak kazanır.
    yeni = _calistir("sayfalar/gorevli.py")
    yeni.text_input[0].set_value("yanlış")
    yeni.button[0].click().run()
    assert any("Şifre hatalı" in e.value for e in yeni.error)


def test_gorevli_kisa_sifreyle_panel_acilmaz(monkeypatch):
    monkeypatch.setenv("GOREVLI_SIFRESI", "kisa")
    at = _calistir("sayfalar/gorevli.py")
    assert any("en az 12 karakter" in e.value for e in at.error)


def test_llm_butcesi_dolunca_kural_moduna_duser(monkeypatch, ortam):
    # LLM "ayarlı" ama bütçe 0: ağ çağrısı yapılmadan kural tabanlı sınıflandırmaya düşülmeli.
    for k, v in {"LLM_BASE_URL": "http://127.0.0.1:1", "LLM_API_KEY": "x", "LLM_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setenv("LLM_DAKIKA_LIMIT", "0")
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("312 numaralı odada prizden kıvılcım çıktı").run()
    _buton(at, "Analiz et").click().run()
    assert not at.exception
    assert any("yoğun" in i.value for i in at.info)
    assert at.session_state.onizleme[1].model == "kural-tabanlı"


def test_ogrenci_aciklamasi_moda_uygun(monkeypatch):
    at = _calistir("sayfalar/ogrenci.py")
    metin = " ".join(c.value for c in at.caption)
    assert "anahtar kelime kurallarıyla" in metin and "yapay zeka modeli" not in metin
    for k, v in {"LLM_BASE_URL": "http://127.0.0.1:1", "LLM_API_KEY": "x", "LLM_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    import streamlit as st

    st.cache_resource.clear()
    at2 = _calistir("sayfalar/ogrenci.py")
    assert "yapay zeka modeli" in " ".join(c.value for c in at2.caption)
