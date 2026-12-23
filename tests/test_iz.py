import json
from datetime import UTC, datetime, timedelta

import pytest

from yurtdesk import iz
from yurtdesk.kural import kural_ile_cikar
from yurtdesk.rag import BM25Indeks, belgeleri_yukle, cevapla


@pytest.fixture
def yol(tmp_path, monkeypatch):
    y = tmp_path / "alt" / "izler.jsonl"
    monkeypatch.setenv("IZ_YOLU", str(y))
    return y


def test_ticket_izi_maskeli_ve_eksiksiz(yol):
    metin = "Oda 312 musluk akıyor, telefonum 0532 123 45 67"
    iz.ticket_izi(metin, kural_ile_cikar(metin))
    ham = yol.read_text(encoding="utf-8")
    assert "532" not in ham
    k = iz.oku()[0]
    assert k["olay"] == "ticket" and k["model"] == "kural-tabanlı" and "[TELEFON]" in k["girdi"]
    assert k["cikti"]["kategori"] == "tesisat" and k["hata"] is None
    assert {"zaman", "prompt_surumu", "girdi_token", "cikti_token", "maliyet_usd", "sure_sn", "deneme"} <= k.keys()


def test_rag_izi_getirilen_maddeleri_yazar(yol):
    soru = "Odamda kettle kullanabilir miyim?"
    iz.rag_izi(soru, cevapla(soru, BM25Indeks(belgeleri_yukle("belgeler"))))
    k = iz.oku()[0]
    assert k["olay"] == "rag" and "14" in k["kaynaklar"] and k["mod"] == "cikarimsal"


def test_hata_da_izlenir(yol):
    iz.ticket_izi("musluk akıyor", hata=TimeoutError("gizli ayrıntı"))
    assert iz.oku()[0]["hata"] == "TimeoutError"
    assert "gizli" not in yol.read_text(encoding="utf-8")


def test_eski_izler_silinir_bozuk_satir_atlanir(yol):
    yol.parent.mkdir(parents=True)
    eski = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    yeni = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    satirlar = [json.dumps({"zaman": eski}), "bozuk{", json.dumps({"zaman": yeni})]
    yol.write_text("\n".join(satirlar) + "\n", encoding="utf-8")
    iz.eskileri_sil(yol, gun=30)
    assert [k["zaman"] for k in iz.oku()] == [yeni]


def test_yazilamayan_iz_uygulamayi_dusurmez(tmp_path, monkeypatch):
    engel = tmp_path / "dosya"
    engel.write_text("x")
    monkeypatch.setenv("IZ_YOLU", str(engel / "izler.jsonl"))
    iz.ticket_izi("musluk akıyor", hata=ValueError())
    assert iz.oku() == []


def test_kapatilabilir(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("IZ_YOLU", "kapali")
    iz.ticket_izi("musluk akıyor", hata=ValueError())
    assert list(tmp_path.iterdir()) == []


def test_prompt_surumu_prompta_gore_degisir():
    assert iz.prompt_surumu("a") != iz.prompt_surumu("b")
    assert iz.prompt_surumu("a") == iz.prompt_surumu("a")


@pytest.mark.parametrize("ayrac", ["\u2028", "\u2029", "\x85", "\x0b"])
def test_unicode_satir_ayraci_kaydi_bolmez(yol, ayrac):
    metin = f"Oda 312 musluk{ayrac}akıyor"
    iz.ticket_izi(metin, kural_ile_cikar(metin))
    assert [k["girdi"] for k in iz.oku()] == [metin]
    iz.eskileri_sil(yol, 30)
    assert len(iz.oku()) == 1
