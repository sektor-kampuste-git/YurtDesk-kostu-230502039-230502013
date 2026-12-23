import tomllib
from pathlib import Path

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


def test_giris_koruyucu_kuresel_esik_ortak_kovaya_duser():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=5, kuresel_limit=3, kova_araligi_sn=2)
    for i in range(3):
        assert k.karar(f"10.0.0.{i}", simdi=0).izin
    # Küresel eşik aşıldı: herkes ortak kovadan geçer, 2 sn'de en fazla 1 deneme.
    assert k.karar("10.0.0.99", simdi=1).izin is True
    red = k.karar("10.0.0.98", simdi=1.5)
    assert red.izin is False and red.sebep == "yogun"
    assert k.karar("10.0.0.98", simdi=3.1).izin is False  # her kova toplam hızın yarısı: 4 sn'de 1
    assert k.karar("10.0.0.98", simdi=5.1).izin is True


def test_giris_koruyucu_bilinmeyen_anahtar_paralelde_bile_sinirli():
    from yurtdesk.ayarlar import BILINMEYEN_ISTEMCI, GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=5, kuresel_limit=1000, kova_araligi_sn=2)
    # Aynı anda gelen 50 istek: uyutma yok, yalnızca biri geçer (paralel istekler kovayı aşamaz).
    kararlar = [k.karar(BILINMEYEN_ISTEMCI, simdi=10.0) for _ in range(50)]
    assert sum(x.izin for x in kararlar) == 1
    assert all(x.sebep == "yogun" for x in kararlar if not x.izin)
    assert k.karar(BILINMEYEN_ISTEMCI, simdi=14.0).izin is True  # süre dolunca yeni hak


def test_giris_koruyucu_bellek_siniri_aktif_kayit_atilmaz():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=1, kuresel_limit=10_000, maks_istemci=3, pencere_sn=300)
    for i in range(3):
        assert k.karar(f"10.0.0.{i}", simdi=0).izin
    assert k.karar("10.0.0.0", simdi=1).izin is False  # sınırda
    # Tablo aktif kayıtlarla dolu: yeni IP eskisini atıp onun sayacını sıfırlayamaz, ortak kovaya düşer.
    for i in range(3, 50):
        k.karar(f"10.0.0.{i}", simdi=2)
    assert len(k._istemciler) == 3
    assert k.karar("10.0.0.0", simdi=3).izin is False  # sayaç sıfırlanmadı
    # Pencere dolunca eski kayıtlar atılabilir.
    assert k.karar("10.0.0.200", simdi=400).izin is True
    assert len(k._istemciler) == 3


def test_istemci_anahtari_normalizasyonu():
    from yurtdesk.ayarlar import GirisKoruyucu

    n = GirisKoruyucu.anahtar_normalize
    assert n("203.0.113.5") == "203.0.113.5"
    assert n("2001:db8:1:2:aaaa::1") == n("2001:db8:1:2f:bbbb::9") == "2001:db8:1::/56"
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


def test_ip_sinirina_takilan_deneme_kuresel_sayaci_sisirmez():
    from yurtdesk.ayarlar import GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=2, kuresel_limit=5, kova_araligi_sn=2)
    for t in range(100):  # tek IP sınıra takıldıktan sonra da denemeye devam ediyor
        k.karar("6.6.6.6", simdi=t * 0.01)
    # Yalnızca kabul edilen 2 deneme küresel sayaca girdi: başka bir IP ortak kovaya itilmez.
    assert all(k.karar("10.0.0.1", simdi=1.0 + i * 0.01).izin for i in range(2))


def test_anonim_trafik_bilinen_istemcinin_kovasini_tuketmez():
    from yurtdesk.ayarlar import BILINMEYEN_ISTEMCI, GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=5, kuresel_limit=3, kova_araligi_sn=2)
    for i in range(50):  # anonim sel: küresel eşiği aşar ve anonim kovayı tüketir
        k.karar(BILINMEYEN_ISTEMCI, simdi=10.0 + i * 0.001)
    # Bilinen görevli IP'si küresel eşik nedeniyle kovaya düşer ama anonim trafiğin kovası ayrıdır.
    assert k.karar("192.0.2.10", simdi=10.1).izin is True


def test_kovalarin_toplam_hizi_tek_kova_kadar():
    from yurtdesk.ayarlar import BILINMEYEN_ISTEMCI, GirisKoruyucu

    k = GirisKoruyucu(istemci_limiti=10_000, kuresel_limit=0, kova_araligi_sn=2)
    # Küresel eşik 0: bilinen istemciler küresel kovadan, anonimler anonim kovadan geçer.
    gecen = 0
    for adim in range(400):  # 40 sn boyunca her 0.1 sn'de iki türden de deneme
        simdi = adim * 0.1
        gecen += k.karar(BILINMEYEN_ISTEMCI, simdi=simdi).izin
        gecen += k.karar("192.0.2.1", simdi=simdi).izin
    assert gecen <= 40 / 2 + 2  # iki kova birlikte en fazla 2 sn'de 1 (kenar etkisi payı)


def test_env_ornegi_kopyalaninca_cevrimdisi_mod(monkeypatch):
    # README: "cp .env.example .env" sonrası anahtar girilmeden uygulama çevrimdışı modda açılmalı.
    from pathlib import Path

    from dotenv import dotenv_values

    from yurtdesk.ayarlar import llm_ayarli

    degerler = dotenv_values(Path(__file__).parent.parent / ".env.example")
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
        if degerler.get(k):
            monkeypatch.setenv(k, degerler[k])
    monkeypatch.setattr("yurtdesk.ayarlar.load_dotenv", lambda: None)
    assert llm_ayarli() is False, ".env.example içinde dolu (sahte) bir LLM anahtarı var"


KOK = Path(__file__).parent.parent


def _env_ornegi() -> dict[str, str]:
    """.env.example'ı `docker --env-file` gibi okur: '=' sonrası her şey (yorum dahil) değerdir."""
    satirlar = (KOK / ".env.example").read_text(encoding="utf-8").splitlines()
    return dict(s.split("=", 1) for s in satirlar if s and not s.startswith("#"))


def test_env_ornegi_docker_env_file_ile_uyumlu():
    assert {k: v for k, v in _env_ornegi().items() if "#" in v or v != v.strip()} == {}


def test_secrets_ornegi_env_ornegiyle_ayni_modeli_kullanir():
    secrets = tomllib.loads((KOK / ".streamlit/secrets.toml.example").read_text(encoding="utf-8"))
    assert secrets["LLM_MODEL"] == _env_ornegi()["LLM_MODEL"].split("#")[0].strip()


def test_tema_yazi_tipleri_streamlit_tarafindan_kabul_edilir():
    # Hatalı yazı tipi tanımı sayfayı bozmaz ama tüm temayı sessizce devre dışı bırakır; AppTest bunu görmez.
    tema = tomllib.loads((KOK / ".streamlit/config.toml").read_text(encoding="utf-8"))["theme"]
    for anahtar in ("font", "headingFont"):
        assert tema[anahtar].count("family=") == 1, anahtar
