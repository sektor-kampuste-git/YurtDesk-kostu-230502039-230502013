import tomllib

import pytest

from araclar.anahtar_yenile import satiri_degistir


def test_yalnizca_anahtar_satiri_degisir():
    assert satiri_degistir("A=1\nLLM_API_KEY=eski\nB=2\n", "LLM_API_KEY=yeni\\1") == "A=1\nLLM_API_KEY=yeni\\1\nB=2\n"
    toml = satiri_degistir('LLM_API_KEY = "eski"\nLLM_MODEL = "m"\n', 'LLM_API_KEY = "yeni"')
    assert tomllib.loads(toml) == {"LLM_API_KEY": "yeni", "LLM_MODEL": "m"}


def test_anahtar_satiri_yoksa_hata():
    with pytest.raises(ValueError):
        satiri_degistir("A=1\n", "LLM_API_KEY=x")
