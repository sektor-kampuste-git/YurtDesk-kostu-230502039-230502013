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
    monkeypatch.setenv("IZ_YOLU", str(tmp_path / "izler.jsonl"))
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


def _html(at: AppTest) -> str:
    return " ".join(e.proto.body for e in at.get("html"))


def test_ogrenci_akisi_kaydeder(ortam):
    at = _calistir("sayfalar/ogrenci.py")
    assert any("Çevrimdışı mod" in c.value for c in at.caption)
    at.text_area[0].set_value("312 numaralı odada prizden kıvılcım çıktı").run()
    _buton(at, "Önizle").click().run()
    assert not at.exception
    onizleme = _html(at)
    assert "Elektrik" in onizleme and ">Acil<" in onizleme and "<b>312</b>" in onizleme
    _buton(at, "Görevliye gönder").click().run()
    assert not at.exception

    kayitlar = SqliteDeposu(ortam).listele()
    assert len(kayitlar) == 1 and kayitlar[0].metin == "312 numaralı odada prizden kıvılcım çıktı"
    assert at.session_state.gonderilen_idler == [kayitlar[0].id]
    assert at.text_area[0].value == ""  # form yeni talep için boşalır
    assert "Gönderildi" in _html(at)


def test_ogrenci_ornek_secince_mesaj_dolar():
    at = _calistir("sayfalar/ogrenci.py")
    at.button_group[0].set_value("Akan musluk").run()
    assert not at.exception
    assert "musluk sabahtan beri akıyor" in at.text_area[0].value


def test_ogrenci_onizlemeden_sonra_degisen_mesaj_gonderilemez():
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("B blokta musluk akıyor").run()
    _buton(at, "Önizle").click().run()
    assert _buton(at, "Görevliye gönder").disabled is False
    at.text_area[0].set_value("C blokta priz bozuk").run()
    assert _buton(at, "Görevliye gönder").disabled is True


def test_ogrenci_kisa_girdi_uyarir():
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("abc").run()
    _buton(at, "Önizle").click().run()
    assert any("birkaç kelime" in w.value for w in at.warning)


def test_ogrenci_hiz_siniri():
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("musluk akıyor banyoda").run()
    for _ in range(6):
        _buton(at, "Önizle").click().run()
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
    at.button(key=f"hizli_{talep_id}").click().run()
    assert not at.exception
    assert depo.getir(talep_id).durum is Durum.ONAYLANDI
    assert any(m.label == "Bekleyen" and m.value == "0" for m in at.metric)


def _panel(ortam, *metinler: str) -> tuple[SqliteDeposu, list[int], AppTest]:
    from yurtdesk.kural import kural_ile_cikar

    depo = SqliteDeposu(ortam)
    idler = [depo.ekle(m, kural_ile_cikar(m)) for m in metinler]
    at = AppTest.from_file(str(KOK / "sayfalar/gorevli.py"), default_timeout=30)
    at.session_state.gorevli_girisi = True
    at.run()
    assert not at.exception, at.exception
    return depo, idler, at


def test_gorevli_oneriyi_duzeltip_onaylar(ortam):
    depo, [talep_id], at = _panel(ortam, "koridorda lamba titriyor")
    at.button(key=f"incele_{talep_id}").click().run()
    next(t for t in at.text_input if t.label == "Blok").set_value("c")
    next(t for t in at.text_area if "Görevli notu" in t.label).set_value("Yarın bakılacak")
    _buton(at, "Kaydet ve onayla").click().run()
    assert not at.exception
    k = depo.getir(talep_id)
    assert (k.durum, k.ticket.konum.blok, k.gorevli_notu, k.duzeltildi) == (
        Durum.ONAYLANDI,
        "C",
        "Yarın bakılacak",
        True,
    )


def test_gorevli_gecersiz_duzeltme_kaydedilmez(ortam):
    depo, [talep_id], at = _panel(ortam, "koridorda lamba titriyor")
    at.button(key=f"incele_{talep_id}").click().run()
    next(t for t in at.text_input if t.label == "Oda").set_value("abc")
    _buton(at, "Kaydet ve onayla").click().run()
    assert any("Kaydedilemedi" in e.value for e in at.error)
    assert depo.getir(talep_id).durum is Durum.BEKLEMEDE


def test_gorevli_hizli_karar_baska_gorevlinin_kararini_ezmez(ortam):
    depo, [talep_id], at = _panel(ortam, "koridorda lamba titriyor")
    depo.guncelle(talep_id, ticket=depo.getir(talep_id).ticket, durum=Durum.REDDEDILDI, gorevli_notu="mükerrer")
    at.button(key=f"hizli_{talep_id}").click().run()
    assert not at.exception
    k = depo.getir(talep_id)
    assert (k.durum, k.gorevli_notu) == (Durum.REDDEDILDI, "mükerrer")


def test_gorevli_acik_form_baska_gorevlinin_kararini_ezmez(ortam):
    depo, [talep_id], at = _panel(ortam, "koridorda lamba titriyor")
    at.button(key=f"incele_{talep_id}").click().run()
    # Form açıkken başka bir görevli not ekler; durum aynı kaldığı için talep listede durur.
    depo.guncelle(talep_id, ticket=depo.getir(talep_id).ticket, durum=Durum.BEKLEMEDE, gorevli_notu="usta çağrıldı")
    _buton(at, "Kaydet ve onayla").click().run()
    assert not at.exception
    assert any("başka bir görevli" in w.value for w in at.warning)
    k = depo.getir(talep_id)
    assert (k.durum, k.gorevli_notu) == (Durum.BEKLEMEDE, "usta çağrıldı")
    # Güncel hali gördükten sonra yeniden kaydedebilir.
    _buton(at, "Kaydet ve onayla").click().run()
    assert depo.getir(talep_id).durum is Durum.ONAYLANDI


def test_gorevli_kuyrugu_sayfalanir(ortam):
    _, _, at = _panel(ortam, *[f"koridorda lamba titriyor {i}" for i in range(23)])
    assert sum(b.label == "İncele" for b in at.button) == 20
    _buton(at, "Daha fazla göster (3)").click().run()
    assert sum(b.label == "İncele" for b in at.button) == 23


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
    _buton(at, "Önizle").click().run()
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


def test_iz_kaydi_yazilir_ve_panelde_gorunur(tmp_path):
    from yurtdesk import iz

    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("Oda 312 musluk akıyor, 0532 123 45 67").run()
    _buton(at, "Önizle").click().run()
    assert not at.exception
    assert [k["olay"] for k in iz.oku()] == ["ticket"]

    at = _calistir("sayfalar/gorevli.py")
    at.text_input[0].set_value("test-sifresi")
    _buton(at, "Giriş yap").click().run()
    assert not at.exception
    assert "[TELEFON]" in at.dataframe[0].value["girdi"][0]


def test_ogrenciye_gizlilik_bilgisi_gosterilir():
    at = _calistir("sayfalar/ogrenci.py")
    assert any("İsim yazmayın" in c.value for c in at.caption)


@pytest.fixture
def ulasilamayan_model(monkeypatch):
    import httpx
    import streamlit as st
    from openai import APIConnectionError
    from openai.resources.chat.completions import Completions

    def kesinti(*_, **__):
        raise APIConnectionError(request=httpx.Request("POST", "http://127.0.0.1:1"))

    monkeypatch.setattr(Completions, "create", kesinti)

    for k, v in {"LLM_BASE_URL": "http://127.0.0.1:1", "LLM_API_KEY": "x", "LLM_MODEL": "m"}.items():
        monkeypatch.setenv(k, v)
    st.cache_resource.clear()
    yield
    st.cache_resource.clear()


def test_model_servisi_cokunce_talep_yine_gonderilebilir(ulasilamayan_model):
    """23.12 ölçümünde sağlayıcı 503 verdi; acil bir arızayı bildiren öğrenci hata ekranında kalmamalı."""
    from yurtdesk import iz

    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value("312 numaralı odada prizden kıvılcım çıktı").run()
    _buton(at, "Önizle").click().run()
    assert not at.exception and not at.error
    assert any("ulaşılamıyor" in i.value for i in at.info)
    assert at.session_state.onizleme[1].model == "kural-tabanlı"
    assert any(k.get("hata") == "APIConnectionError" for k in iz.oku())  # kesinti izlerde görünür


def test_model_servisi_cokunce_maddeler_gosterilir(ulasilamayan_model):
    at = _calistir("sayfalar/yonetmelik.py")
    at.chat_input[0].set_value("Odamda kettle kullanabilir miyim?").run()
    assert not at.exception and not at.error
    assert at.session_state.rag_gecmisi[-1][1].mod == "cikarimsal"


def test_iz_tablosu_formul_calistirmaz():
    """Tablo CSV olarak indirilebilir; öğrenci metni formülle başlayabilir."""
    at = _calistir("sayfalar/ogrenci.py")
    at.text_area[0].set_value('=HYPERLINK("http://x","tıkla") musluk akıyor').run()
    _buton(at, "Önizle").click().run()
    at = _calistir("sayfalar/gorevli.py")
    at.text_input[0].set_value("test-sifresi")
    _buton(at, "Giriş yap").click().run()
    assert at.dataframe[0].value["girdi"][0].startswith("'=")
