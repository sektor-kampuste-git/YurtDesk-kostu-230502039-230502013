"""LLM anahtarını yeniler: gizli sorar, dener, `.env` ve `.streamlit/secrets.toml` içine yazar.

    uv run python -m araclar.anahtar_yenile

Windows'ta Streamlit Secrets'a yapıştırılacak satırı panoya kopyalar. Anahtar ekrana yazılmaz.
"""

from __future__ import annotations

import getpass
import json
import re
import sys
from dataclasses import replace
from pathlib import Path

from openai import OpenAIError

from araclar.bulut_ayari import _panoya
from yurtdesk.llm import LLMAyarlari, istemci_olustur

_SATIR = re.compile(r"^LLM_API_KEY[ \t]*=.*$", re.M)


def satiri_degistir(metin: str, satir: str) -> str:
    yeni, adet = _SATIR.subn(lambda _: satir, metin)
    if adet != 1:
        raise ValueError(f"LLM_API_KEY satırı bir kez geçmeli, {adet} kez bulundu.")
    return yeni


def main() -> int:
    anahtar = getpass.getpass("Yeni Gemini anahtarı (yapıştırınca görünmez): ").strip()
    if not re.fullmatch(r"[\w.-]{20,}", anahtar, re.A):
        print("Bu bir anahtara benzemiyor. Komutu yeniden çalıştırıp tekrar yapıştırın.")
        return 2
    ayarlar = replace(LLMAyarlari.ortamdan(), api_key=anahtar)
    try:
        istemci_olustur(ayarlar).chat.completions.create(
            model=ayarlar.model, messages=[{"role": "user", "content": "Merhaba"}], max_tokens=5
        )
    except OpenAIError as e:
        print(f"Anahtar çalışmadı ({type(e).__name__}). Hiçbir dosya değişmedi.")
        return 1
    toml = f"LLM_API_KEY = {json.dumps(anahtar)}"
    dosyalar = {Path(".env"): f"LLM_API_KEY={anahtar}", Path(".streamlit/secrets.toml"): toml}
    yeni = {y: satiri_degistir(y.read_text(encoding="utf-8"), s) for y, s in dosyalar.items() if y.exists()}
    for yol, metin in yeni.items():
        yol.write_text(metin, encoding="utf-8")
    print("Yeni anahtar çalışıyor. Güncellenen: " + ", ".join(map(str, yeni)))
    if sys.platform == "win32":
        _panoya(toml)
        print("Panoya kopyalandı: Streamlit Secrets'taki LLM_API_KEY satırının yerine yapıştırın.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
