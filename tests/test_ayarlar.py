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


def test_giris_koruyucu_kilitlemez_yavaslatir():
    from yurtdesk.ayarlar import GirisKoruyucu

    uykular: list[float] = []
    k = GirisKoruyucu(istemci_esigi=3, maks_gecikme_sn=30, kuresel_esik=50, uyu=uykular.append)
    assert k.gecikme("ip-a", simdi=0) == 0
    for t in range(3):
        k.hata("ip-a", simdi=t)
    assert k.gecikme("ip-a", simdi=3) == 1  # 3. hatadan sonra 1 sn
    for t in range(3, 10):
        k.hata("ip-a", simdi=t)
    assert k.gecikme("ip-a", simdi=10) == 30  # üstel artış, tavan 30 sn
    assert k.gecikme("ip-b", simdi=10) == 0  # başka istemci etkilenmez (küresel eşik aşılmadı)
    assert k.bekle("ip-a", simdi=10) == 30 and uykular == [30]
    assert k.gecikme("ip-a", simdi=400) == 0  # pencere dolunca sıfırlanır


def test_giris_koruyucu_kuresel_yavaslatma():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_esigi=3, kuresel_esik=5, kuresel_gecikme_sn=3, uyu=lambda s: None)
    for i in range(5):
        k.hata(f"ip-{i}", simdi=0)  # her istemci eşiğin altında, toplam küresel eşikte
    assert k.gecikme("yeni-ip", simdi=1) == 3


def test_sifre_guclu_mu():
    from yurtdesk.ayarlar import MIN_SIFRE_UZUNLUGU, sifre_yeterince_uzun

    assert MIN_SIFRE_UZUNLUGU == 12
    assert sifre_yeterince_uzun("x" * 12) and not sifre_yeterince_uzun("kisa")
