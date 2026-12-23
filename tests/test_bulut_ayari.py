import tomllib

import pytest

from araclar.bulut_ayari import baglanti_adresi, birlestir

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
