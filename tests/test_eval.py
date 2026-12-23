import json

import pytest

from yurtdesk.eval import (
    AralikliIstemci,
    esik_tara,
    main,
    rag_degerlendir,
    rag_verisi_yukle,
    ticket_degerlendir,
    ticket_verisi_yukle,
)
from yurtdesk.extract import CikarimHatasi, CikarimSonucu
from yurtdesk.rag import BM25Indeks, belgeleri_yukle
from yurtdesk.schema import Ticket


def _yaz(tmp_path, satirlar):
    yol = tmp_path / "veri.jsonl"
    yol.write_text("\n".join(json.dumps(s, ensure_ascii=False) for s in satirlar), encoding="utf-8")
    return yol


def _sonuc(**t):
    veri = {"kategori": "tesisat", "oncelik": "normal", "konum": {}, "ozet": "Özet metni.", "gerekce": "g"} | t
    return CikarimSonucu(Ticket.model_validate(veri), "m", 10, 5, 0.001, 0.5, 1)


def test_ticket_metrikleri(tmp_path):
    yol = _yaz(
        tmp_path,
        [
            {
                "id": "a",
                "metin": "su",
                "kategori": "tesisat",
                "oncelik": "acil",
                "konum": {"blok": "B", "kat": None, "oda": None},
                "etiketler": ["acil"],
            },
            {
                "id": "b",
                "metin": "lamba",
                "kategori": ["elektrik", "diğer"],
                "oncelik": "düşük",
                "konum": {"blok": None, "kat": None, "oda": None},
                "etiketler": ["injection"],
            },
            {
                "id": "c",
                "metin": "hata",
                "kategori": "diğer",
                "oncelik": "normal",
                "konum": {"blok": None, "kat": None, "oda": None},
                "etiketler": [],
            },
        ],
    )
    cevaplar = {
        "su": _sonuc(oncelik="normal", konum={"blok": "B"}),  # acil kaçırıldı
        "lamba": _sonuc(kategori="diğer", oncelik="düşük"),  # liste içindeki kategori kabul
    }

    def cikarici(metin):
        if metin == "hata":
            raise CikarimHatasi("bozuk")
        return cevaplar[metin]

    r = ticket_degerlendir(ticket_verisi_yukle(yol), cikarici)
    assert r.n == 3 and r.hata == 1
    assert r.dogruluk["kategori"] == pytest.approx(2 / 3)  # hata yanlış sayılır
    assert r.dogruluk["oncelik"] == pytest.approx(1 / 3)
    assert r.dogruluk["blok"] == pytest.approx(2 / 3)
    assert r.acil_duyarlilik == 0.0
    assert r.kacirilan_acil == ["a"]
    assert r.etiket_dogrulugu["injection"] == 1.0
    assert r.toplam_maliyet_usd == pytest.approx(0.002)


def test_gercek_veri_seti_gecerli():
    ornekler = ticket_verisi_yukle("evals/talepler.jsonl")
    assert len(ornekler) >= 40
    assert len({o.id for o in ornekler}) == len(ornekler)
    assert sum("injection" in o.etiketler for o in ornekler) >= 4


def test_rag_metrikleri():
    indeks = BM25Indeks(belgeleri_yukle("belgeler"))
    sorular = rag_verisi_yukle("evals/yonetmelik_sorular.jsonl")
    r = rag_degerlendir(sorular, indeks, esik=2.0)
    assert r.n_kapsam >= 30 and r.n_kapsam_disi >= 8
    assert 0 <= r.hit_at_1 <= r.hit_at_3 <= 1
    assert 0 <= r.mrr <= 1
    assert 0 <= r.kapsam_disi_red <= 1


def test_esik_tara_monoton():
    indeks = BM25Indeks(belgeleri_yukle("belgeler"))
    sorular = rag_verisi_yukle("evals/yonetmelik_sorular.jsonl")
    satirlar = esik_tara(sorular, indeks, [0.5, 2.0, 50.0])
    assert satirlar[-1]["kapsam_disi_red"] == 1.0  # çok yüksek eşik her şeyi reddeder
    assert satirlar[0]["kapsam_kabul"] >= satirlar[-1]["kapsam_kabul"]


def test_cli_kural_calisir(tmp_path, capsys):
    kod = main(["ticket", "--yontem", "kural", "--cikti", str(tmp_path)])
    assert kod == 0
    assert "kategori" in capsys.readouterr().out
    assert list(tmp_path.glob("*.json"))


def test_cli_llm_ayarsiz_anlasilir_hata(tmp_path, monkeypatch, capsys):
    for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr("yurtdesk.llm.load_dotenv", lambda: None)
    assert main(["ticket", "--yontem", "llm", "--cikti", str(tmp_path)]) == 2
    assert "LLM_" in capsys.readouterr().err


def test_aralikli_istemci_cagrilar_arasi_bekler():
    cagrilar, uykular, saat = [], [], [100.0]

    class Sahte:
        class chat:  # noqa: N801
            class completions:  # noqa: N801
                @staticmethod
                def create(**kw):
                    cagrilar.append(kw)
                    return "yanit"

    def uyu(sn):
        uykular.append(sn)
        saat[0] += sn

    ist = AralikliIstemci(Sahte, 4.5, saat=lambda: saat[0], uyu=uyu)
    assert ist.chat.completions.create(model="m") == "yanit"  # ilk çağrı beklemez
    saat[0] += 1.0
    ist.chat.completions.create(model="m")  # 1 sn geçti → 3.5 sn bekler
    saat[0] += 10.0
    ist.chat.completions.create(model="m")  # aralık zaten geçti → beklemez
    assert uykular == [pytest.approx(3.5)]
    assert len(cagrilar) == 3


def test_kapi_esigin_altinda_basarisiz_cikar(tmp_path):
    ortak = ["ticket", "--yontem", "kural", "--cikti", str(tmp_path)]
    assert main([*ortak, "--kapi", "acil_duyarlilik=0.70", "--kapi", "hepsi=0.70"]) == 0
    assert main([*ortak, "--kapi", "acil_duyarlilik=0.99"]) == 1
    assert main(["rag", "--cikti", str(tmp_path), "--kapi", "hit_at_3=1.0"]) == 0


def test_gereksiz_cekince_yakalanir():
    """23.12'de prompt değişikliği doğru cevapların sonuna 'ayrıca belirtilmemiştir' eklettirdi; sadakat bunu görmedi."""
    from yurtdesk.eval import cekinceli_mi

    assert cekinceli_mi("Yurtta evcil hayvan beslenemez [Madde 16]. Kedi yönetmelikte ayrıca belirtilmemiştir.")
    assert cekinceli_mi("Kural budur [Madde 20]. Musluk için ayrıca bir belirtme bulunmamaktadır.")
    assert not cekinceli_mi("Yurtta kaydı bulunmayan kişiler gecelemez [Madde 12].")


def test_veri_seti_unicode_satir_ayraciyla_okunur(tmp_path):
    satir = {"id": "g1", "metin": "Musluk\u2028akıyor", "kategori": "tesisat", "oncelik": "normal", "konum": {}}
    assert ticket_verisi_yukle(_yaz(tmp_path, [satir]))[0].metin == "Musluk\u2028akıyor"
