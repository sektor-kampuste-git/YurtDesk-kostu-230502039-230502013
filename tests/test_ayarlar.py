from yurtdesk.ayarlar import AKTARILAN_ANAHTARLAR, hiz_siniri, llm_ayarli, secretleri_ortama_aktar, sifre_dogru


def test_secretler_ortama_aktarilir_ama_mevcut_degeri_ezmez(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "ortamdaki")
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    aktarilan = secretleri_ortama_aktar({"LLM_MODEL": "secret", "LLM_API_KEY": "k", "ALAKASIZ": "x"})
    import os

    assert os.environ["LLM_MODEL"] == "ortamdaki"
    assert os.environ["LLM_API_KEY"] == "k"
    assert aktarilan == ["LLM_API_KEY"]
    assert "ALAKASIZ" not in os.environ
    assert "DATABASE_URL" in AKTARILAN_ANAHTARLAR


def test_secret_okunamazsa_sessizce_gecer():
    class Bozuk:
        def __contains__(self, k):
            raise FileNotFoundError("secrets.toml yok")

    assert secretleri_ortama_aktar(Bozuk()) == []


def test_llm_ayarli(monkeypatch):
    monkeypatch.setattr("yurtdesk.ayarlar.load_dotenv", lambda: None)
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.setenv(k, "x")
    assert llm_ayarli() is True
    monkeypatch.delenv("LLM_API_KEY")
    assert llm_ayarli() is False


def test_sifre(monkeypatch):
    monkeypatch.delenv("GOREVLI_SIFRESI", raising=False)
    assert sifre_dogru("herhangi") is False  # şifre tanımlı değilse panel kapalı
    monkeypatch.setenv("GOREVLI_SIFRESI", "doğru-şifre")
    assert sifre_dogru("doğru-şifre") is True
    assert sifre_dogru("yanlış") is False
    assert sifre_dogru("") is False


def test_hiz_siniri():
    zamanlar: list[float] = []
    for i in range(5):
        izin, zamanlar = hiz_siniri(zamanlar, simdi=100.0 + i, pencere_sn=60, maks=5)
        assert izin
    izin, zamanlar = hiz_siniri(zamanlar, simdi=110.0, pencere_sn=60, maks=5)
    assert not izin and len(zamanlar) == 5
    izin, zamanlar = hiz_siniri(zamanlar, simdi=161.0, pencere_sn=60, maks=5)  # ilk istek pencereden çıktı
    assert izin


def test_kayan_pencere_surec_geneli():
    from yurtdesk.ayarlar import KayanPencere

    p = KayanPencere(maks=3, pencere_sn=10)
    assert [p.dene(simdi=t) for t in (0, 1, 2, 3)] == [True, True, True, False]
    assert p.dolu(simdi=5) is True
    assert p.dene(simdi=10.5) is True  # 0 anındaki kayıt pencereden çıktı


def test_kayan_pencere_kilitlenme_sayaci():
    from yurtdesk.ayarlar import KayanPencere

    hatalar = KayanPencere(maks=2, pencere_sn=300)
    hatalar.ekle(simdi=0)
    assert hatalar.dolu(simdi=1) is False
    hatalar.ekle(simdi=2)
    assert hatalar.dolu(simdi=3) is True
    assert hatalar.dolu(simdi=301) is False


def test_csv_hucre_temizleme():
    from yurtdesk.ayarlar import csv_guvenli

    assert csv_guvenli('=HYPERLINK("http://x")') == '\'=HYPERLINK("http://x")'
    for tehlikeli in ("+1", "-2+3", "@SUM(A1)", "\tx", "\rx"):
        assert csv_guvenli(tehlikeli).startswith("'")
    assert csv_guvenli("musluk akıyor") == "musluk akıyor"
    assert csv_guvenli(None) == "" and csv_guvenli(3) == 3


def test_kayan_pencere_geri_al():
    from yurtdesk.ayarlar import KayanPencere

    p = KayanPencere(maks=1, pencere_sn=60)
    assert p.dene(simdi=0) is True
    p.geri_al()
    assert p.dene(simdi=1) is True


def test_giris_koruyucu_ip_basina_sert_sinir():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=3, kuresel_limit=100, pencere_sn=300)
    # Hak şifre kontrolünden ÖNCE alınır: paralel istekler de sayılır.
    assert [k.karar("1.1.1.1", simdi=t).izin for t in range(4)] == [True, True, True, False]
    assert k.karar("2.2.2.2", simdi=4).izin is True  # başka IP etkilenmez
    assert k.kalan_sure("1.1.1.1", simdi=10) == 290
    assert k.karar("1.1.1.1", simdi=301).izin is True  # pencere dolunca hak geri gelir


def test_giris_koruyucu_basarili_giris_sayaci_sifirlar():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=2, kuresel_limit=100)
    assert k.karar("1.1.1.1", simdi=0).izin and k.karar("1.1.1.1", simdi=1).izin
    k.basarili("1.1.1.1")
    assert k.karar("1.1.1.1", simdi=2).izin is True


def test_giris_koruyucu_kuresel_sinir_reddetmez_yavaslatir():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=5, kuresel_limit=3, yavaslatma_sn=2)
    for i in range(3):
        assert k.karar(f"10.0.0.{i}", simdi=0).gecikme_sn == 0
    karar = k.karar("10.0.0.99", simdi=1)
    assert karar.izin is True and karar.gecikme_sn == 2  # doğru şifre reddedilmez, yalnızca gecikir


def test_giris_koruyucu_bilinmeyen_anahtar_kilitlenmez():
    from yurtdesk.ayarlar import BILINMEYEN_ISTEMCI, GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=2, kuresel_limit=100, yavaslatma_sn=2)
    kararlar = [k.karar(BILINMEYEN_ISTEMCI, simdi=t) for t in range(10)]
    assert all(x.izin for x in kararlar)  # paylaşılan anahtarda sert ret yok (herkesi kilitlerdi)
    assert kararlar[0].gecikme_sn == 0 and kararlar[-1].gecikme_sn == 2  # eşikten sonra yavaşlar


def test_giris_koruyucu_bellek_siniri_lru():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=1, kuresel_limit=10_000, maks_istemci=3)
    for i in range(10):
        k.karar(f"10.0.0.{i}", simdi=0)
    assert len(k._istemciler) == 3  # kesin üst sınır
    assert list(k._istemciler) == ["10.0.0.7", "10.0.0.8", "10.0.0.9"]  # en eski kayıtlar atıldı


def test_istemci_anahtari_normalizasyonu():
    from yurtdesk.ayarlar import GirisKoruyucu

    n = GirisKoruyucu.anahtar_normalize
    assert n("203.0.113.5") == "203.0.113.5"
    assert n("2001:db8:1:2:aaaa::1") == n("2001:db8:1:2:bbbb::9") == "2001:db8:1:2::/64"
    assert n(None) == n("") == n("çöp-değer") == "bilinmeyen"


def test_sifre_guclu_mu():
    from yurtdesk.ayarlar import MIN_SIFRE_UZUNLUGU, sifre_yeterince_uzun

    assert MIN_SIFRE_UZUNLUGU == 12
    assert sifre_yeterince_uzun("x" * 12) and not sifre_yeterince_uzun("kisa")


def test_istemci_ip_guvenilir_proxy():
    from yurtdesk.ayarlar import istemci_ip

    xff = "6.6.6.6, 203.0.113.7, 10.1.1.1"  # sahte değer, istemci, iç proxy
    assert istemci_ip("10.9.9.9", xff, guvenilir_proxy=0) == "10.9.9.9"  # başlık yok sayılır (sahtelenebilir)
    assert istemci_ip("10.9.9.9", xff, guvenilir_proxy=1) == "10.1.1.1"
    assert istemci_ip("10.9.9.9", xff, guvenilir_proxy=2) == "203.0.113.7"
    assert istemci_ip("10.9.9.9", "1.1.1.1", guvenilir_proxy=3) is None  # zincir beklenenden kısa: güvenme
    assert istemci_ip(None, None, guvenilir_proxy=1) is None
