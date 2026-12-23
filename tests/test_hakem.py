from types import SimpleNamespace

import pytest

from yurtdesk.hakem import etiketleri_oku, hakeme_sor, hakemi_olc, kappa, ornekleri_yukle, sadakat_metni, sadakat_olc
from yurtdesk.llm import LLMAyarlari
from yurtdesk.rag import belgeleri_yukle

AYARLAR = LLMAyarlari(base_url="http://sahte", api_key="x", model="sahte-model")


def _istemci(*yanitlar):
    kuyruk = list(yanitlar)

    def create(**kw):
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=kuyruk.pop(0)))], usage=None)

    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_kappa():
    assert kappa([True, False, True, False], [True, False, True, False]) == 1.0
    assert kappa([True, True, False, False], [True, False, True, False]) == 0.0
    assert kappa([True, True], [True, True]) == 1.0


def test_hakem_seti_dengeli_ve_maddeleri_var():
    ornekler = ornekleri_yukle("evals/hakem_seti.jsonl")
    nolar = {m.no for m in belgeleri_yukle("belgeler")}
    assert len(ornekler) >= 20
    assert 0.3 <= sum(o["sadik"] for o in ornekler) / len(ornekler) <= 0.7
    assert all(set(o["maddeler"]) <= nolar for o in ornekler)


def test_hakem_yaniti_okunur():
    m = belgeleri_yukle("belgeler")[:1]
    assert hakeme_sor("s", "c", m, _istemci('{"sadik": false, "neden": "sayı yanlış"}'), AYARLAR)[0] is False
    with pytest.raises(ValueError):
        hakeme_sor("s", "c", m, _istemci('{"neden": "?"}'), AYARLAR)


def test_olcum_insan_etiketi_varsa_kalibre_eder(tmp_path):
    maddeler = belgeleri_yukle("belgeler")
    ornekler = [
        {"id": "h1", "soru": "s", "cevap": "c", "maddeler": ["1"], "sadik": True},
        {"id": "h2", "soru": "s", "cevap": "c", "maddeler": ["2"], "sadik": False},
    ]
    evet, hayir = '{"sadik": true, "neden": "a"}', '{"sadik": false, "neden": "b"}'
    r = hakemi_olc(ornekler, maddeler, _istemci(evet, hayir), AYARLAR, insan={})
    assert r["kurgu_uyum"] == 1.0 and r["insan_n"] == 0 and r["insan_kappa"] is None
    r = hakemi_olc(ornekler, maddeler, _istemci(evet, evet), AYARLAR, insan={"h1": True, "h2": False})
    assert r["insan_n"] == 2 and r["insan_uyum"] == 0.5


def test_etiketler_bos_satiri_saymaz(tmp_path):
    d = tmp_path / "e.csv"
    d.write_text("id,sadik\nh1,evet\nh2,\nh3,hayır\n", encoding="utf-8")
    assert etiketleri_oku(d) == {"h1": True, "h3": False}
    assert etiketleri_oku(tmp_path / "yok.csv") == {}


def test_sadakat_rag_raporundan_olculur():
    rapor = {
        "esik": 3.0,
        "ornekler": [
            {"id": "s1", "soru": "a", "cevap": "c1", "getirilen": ["1", "2"], "skorlar": [5.0, 1.0], "atiflar": ["1"]},
            {"id": "s2", "soru": "b", "cevap": "c2", "getirilen": ["2"], "skorlar": [4.0], "atiflar": ["2"]},
            {
                "id": "d1",
                "soru": "x",
                "cevap": "Yönetmelikte ... bulamadım.",
                "getirilen": [],
                "skorlar": [],
                "atiflar": [],
            },
        ],
    }
    istemci = _istemci('{"sadik": true, "neden": "a"}', '{"sadik": false, "neden": "balkon yok"}')
    r = sadakat_olc(rapor, belgeleri_yukle("belgeler"), istemci, AYARLAR)
    assert (r["n"], r["sadakat"]) == (2, 0.5)  # "bulamadım" cevabı ölçülmez
    assert r["satirlar"][0]["maddeler"] == ["1"]  # yalnızca eşiği geçen madde modele gitmişti
    assert "s2" in sadakat_metni(r) and "balkon yok" in sadakat_metni(r)
