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
