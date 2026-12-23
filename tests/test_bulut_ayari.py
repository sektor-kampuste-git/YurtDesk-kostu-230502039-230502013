import os
import stat
import tomllib

import pytest

from araclar.bulut_ayari import baglanti_adresi, birlestir, teslim_et

SABLON = "postgresql://postgres.ref:[YOUR-PASSWORD]@aws-1-eu-west-1.pooler.supabase.com:6543/postgres"


def test_sifredeki_ozel_karakterler_adresi_bozmaz():
    from psycopg.conninfo import conninfo_to_dict

    c = conninfo_to_dict(baglanti_adresi(SABLON, "p@ss/w:rd?#%"))
    assert (c["password"], c["host"], c["port"], c["sslmode"]) == (
        "p@ss/w:rd?#%",
        "aws-1-eu-west-1.pooler.supabase.com",
        "6543",
        "require",
    )


def test_yer_tutucusu_olmayan_adres_reddedilir():
    with pytest.raises(ValueError):
        baglanti_adresi("postgresql://postgres@localhost/postgres", "x")


def test_birlestir_diger_ayarlari_korur():
    metin = birlestir({"LLM_MODEL": "m", "GOREVLI_SIFRESI": 'a"b\\c', "DATABASE_URL": "eski"}, "yeni")
    assert tomllib.loads(metin) == {"LLM_MODEL": "m", "GOREVLI_SIFRESI": 'a"b\\c', "DATABASE_URL": "yeni"}


def test_windowsta_sifre_diske_yazilmaz(tmp_path):
    hedef, pano = tmp_path / "s.toml", []
    teslim_et("SIFRE", hedef, pano.append)
    assert pano == ["SIFRE"] and not hedef.exists()


@pytest.mark.skipif(os.name == "nt", reason="POSIX dosya izinleri")
def test_dosyayi_yalnizca_sahibi_okur(tmp_path):
    hedef = tmp_path / "s.toml"
    hedef.write_text("eski ve daha uzun içerik", encoding="utf-8")
    hedef.chmod(0o644)
    teslim_et("SIFRE", hedef, None)
    assert hedef.read_text(encoding="utf-8") == "SIFRE" and stat.S_IMODE(hedef.stat().st_mode) == 0o600
