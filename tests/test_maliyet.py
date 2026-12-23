import json

import pytest

from yurtdesk.maliyet import Varsayim, birim_maliyetler, hesapla, rapor_metni


@pytest.fixture
def klasor(tmp_path):
    (tmp_path / "20260101-000000_ticket_llm.json").write_text(
        json.dumps({"n": 10, "hata": 0, "toplam_maliyet_usd": 99})
    )
    (tmp_path / "20260201-000000_ticket_llm.json").write_text(
        json.dumps({"n": 10, "hata": 0, "toplam_maliyet_usd": 0.004})
    )
    (tmp_path / "20260201-000000_rag_llm.json").write_text(
        json.dumps({"llm": {"toplam_maliyet_usd": 0.004}, "ornekler": [{}] * 20})
    )
    return tmp_path


def test_birim_maliyet_en_yeni_olcumden_gelir(klasor):
    b = birim_maliyetler(klasor)
    assert b["talep"] == pytest.approx(0.0004) and b["soru"] == pytest.approx(0.0002)


def test_aylik_hesap(klasor):
    v = Varsayim(ogrenci=1000, talep_kisi_ay=2, soru_kisi_ay=5, dakika_kazanc=1.5, saatlik_usd=6, kurulum_usd=300,
                 bakim_saat_ay=2)  # fmt: skip
    r = hesapla(birim_maliyetler(klasor), v)
    assert r["model_ay"] == pytest.approx(2000 * 0.0004 + 5000 * 0.0002)
    assert r["tasarruf_ay"] == pytest.approx(2000 * 1.5 / 60 * 6)
    assert r["net_ay"] == pytest.approx(300 - 1.8 - 12)
    assert r["geri_odeme_ay"] == pytest.approx(300 / r["net_ay"])
    assert "varsayım" in rapor_metni(r).lower()


def test_net_negatifse_geri_odeme_yok(klasor):
    r = hesapla(birim_maliyetler(klasor), Varsayim(ogrenci=1))
    assert r["net_ay"] < 0 and r["geri_odeme_ay"] is None


def test_olcum_yoksa_anlasilir_hata(tmp_path):
    with pytest.raises(RuntimeError, match="ticket --yontem llm"):
        birim_maliyetler(tmp_path)
