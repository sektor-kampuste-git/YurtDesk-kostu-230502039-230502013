"""Streamlit Cloud'a yapıştırılacak secrets metnini hazırlar.

    uv run python -m araclar.bulut_ayari "postgresql://postgres.REF:[YOUR-PASSWORD]@HOST:6543/postgres"

Şifreyi ekranda göstermeden sorar, bağlantıyı dener ve sonucu Windows'ta yalnızca panoya kopyalar; diğer sistemlerde
yalnızca sahibinin okuyabildiği `.streamlit/secrets.bulut.toml` dosyasına yazar. Yerel `secrets.toml` değişmez; yerel
uygulama SQLite kullanmaya devam eder.
"""

from __future__ import annotations

import getpass
import json
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from urllib.parse import quote

KAYNAK = Path(".streamlit/secrets.toml")
HEDEF = Path(".streamlit/secrets.bulut.toml")
_YER_TUTUCU = re.compile(r":\[[A-Z-]+\]@")


def baglanti_adresi(sablon: str, sifre: str) -> str:
    if not _YER_TUTUCU.search(sablon):
        raise ValueError("Adres, Supabase'in verdiği gibi [YOUR-PASSWORD] bölümünü içermeli.")
    adres = _YER_TUTUCU.sub(lambda _: f":{quote(sifre, safe='')}@", sablon.strip())
    return adres if "sslmode=" in adres else adres + ("&" if "?" in adres else "?") + "sslmode=require"


def birlestir(ayarlar: dict[str, object], adres: str) -> str:
    return "".join(f"{k} = {json.dumps(str(v))}\n" for k, v in {**ayarlar, "DATABASE_URL": adres}.items())


def _panoya(metin: str) -> None:
    subprocess.run("clip", input=metin.encode("utf-16-le"), check=True)


def teslim_et(metin: str, hedef: Path, pano: Callable[[str], None] | None) -> str:
    """Pano varsa şifre diske hiç yazılmaz: 0600 Windows'ta etkisizdir, klasör izinleri miras kalır."""
    if pano:
        pano(metin)
        return "Panoya kopyalandı: Streamlit'te Secrets alanına yapıştırın (Ctrl+V)."
    with os.fdopen(os.open(hedef, os.O_WRONLY | os.O_CREAT, 0o600), "w", encoding="utf-8") as f:
        os.chmod(hedef, 0o600)  # önceden gevşek izinle oluşmuş dosya için
        f.truncate(0)
        f.write(metin)
    return f"Ayarlar {hedef} dosyasında: Streamlit'te Secrets alanına yapıştırıp dosyayı silin."


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__)
        return 2
    if not KAYNAK.exists():
        print(f"Önce {KAYNAK} dosyasını oluşturun (örnek: .streamlit/secrets.toml.example).")
        return 2
    from yurtdesk.depo import PostgresDeposu

    try:
        adres = baglanti_adresi(argv[0], getpass.getpass("Supabase veritabanı şifresi (yazarken görünmez): ").strip())
    except ValueError as e:
        print(e)
        return 2
    try:
        toplam = PostgresDeposu(adres).istatistik().toplam
    except Exception as e:  # noqa: BLE001 - ayrıntı bağlantı adresini içerebilir, yazdırılmaz
        print(f"Bağlanılamadı ({type(e).__name__}). Şifreyi kontrol edip yeniden deneyin.")
        return 1
    metin = birlestir(tomllib.loads(KAYNAK.read_text(encoding="utf-8")), adres)
    print(f"Bağlantı çalışıyor, tablo hazır ({toplam} talep).")
    print(teslim_et(metin, HEDEF, _panoya if sys.platform == "win32" else None))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
