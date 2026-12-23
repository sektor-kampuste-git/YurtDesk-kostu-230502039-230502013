"""Yerel iz (trace) kaydı: her model/arama çağrısı için bir JSONL satırı.

Kişisel veri maskelenir, kullanıcı kimliği ve IP yazılmaz, `IZ_SAKLAMA_GUN` günden eski satırlar silinir.
`IZ_YOLU=kapali` kaydı kapatır. İz yazılamazsa uygulama çalışmaya devam eder.

Son kayıtları görmek için: uv run python -m yurtdesk.iz
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sys
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from . import extract, rag
from .gizlilik import maskele

VARSAYILAN_YOL = "veri/izler.jsonl"
VARSAYILAN_SAKLAMA_GUN = 30

_kilit = threading.Lock()
_son_temizlik: dict[Path, datetime] = {}
_log = logging.getLogger(__name__)


def _yol() -> Path | None:
    deger = os.getenv("IZ_YOLU") or VARSAYILAN_YOL
    return None if deger == "kapali" else Path(deger)


def prompt_surumu(prompt: str) -> str:
    """Prompt metninin kısa özeti; prompt değişince izlerdeki sürüm de değişir."""
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:8]


def _satirlar(yol: Path) -> list[dict[str, Any]]:
    kayitlar = []
    try:
        ham = yol.read_text(encoding="utf-8")
    except OSError:
        return []
    for satir in ham.split("\n"):  # splitlines, metindeki U+2028 gibi ayraçlarda da bölerdi
        try:
            kayit = json.loads(satir)
        except json.JSONDecodeError:
            continue  # yarım kalmış satır
        if isinstance(kayit, dict) and "zaman" in kayit:
            kayitlar.append(kayit)
    return kayitlar


def eskileri_sil(yol: Path, gun: int) -> None:
    if not yol.exists():
        return
    sinir = datetime.now(UTC) - timedelta(days=gun)
    kalan = [k for k in _satirlar(yol) if datetime.fromisoformat(k["zaman"]) >= sinir]
    yol.write_text("".join(json.dumps(k, ensure_ascii=False) + "\n" for k in kalan), encoding="utf-8")


def _yaz(kayit: dict[str, Any]) -> None:
    yol = _yol()
    if yol is None:
        return
    simdi = datetime.now(UTC)
    try:
        with _kilit:
            yol.parent.mkdir(parents=True, exist_ok=True)
            if simdi - _son_temizlik.get(yol, datetime.min.replace(tzinfo=UTC)) > timedelta(days=1):
                eskileri_sil(yol, int(os.getenv("IZ_SAKLAMA_GUN") or VARSAYILAN_SAKLAMA_GUN))
                _son_temizlik[yol] = simdi
            with yol.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"zaman": simdi.isoformat()} | kayit, ensure_ascii=False) + "\n")
    except (OSError, ValueError) as e:
        _log.warning("İz yazılamadı: %s", type(e).__name__)


def _hata_adi(hata: Exception | None) -> str | None:
    return type(hata).__name__ if hata else None  # ileti sağlayıcı ayrıntısı içerebilir


def ticket_izi(metin: str, sonuc: extract.CikarimSonucu | None = None, hata: Exception | None = None) -> None:
    _yaz(
        {
            "olay": "ticket",
            "girdi": maskele(metin),
            "cikti": sonuc and json.loads(maskele(sonuc.ticket.model_dump_json())),
            "model": sonuc and sonuc.model,
            "prompt_surumu": prompt_surumu(extract.SISTEM_PROMPTU),
            "girdi_token": sonuc.girdi_token if sonuc else 0,
            "cikti_token": sonuc.cikti_token if sonuc else 0,
            "maliyet_usd": sonuc.maliyet_usd if sonuc else 0.0,
            "sure_sn": round(sonuc.sure_sn, 3) if sonuc else None,
            "deneme": sonuc.deneme_sayisi if sonuc else None,
            "hata": _hata_adi(hata),
        }
    )


def rag_izi(soru: str, cevap: rag.RagCevap | None = None, hata: Exception | None = None) -> None:
    _yaz(
        {
            "olay": "rag",
            "girdi": maskele(soru),
            "cikti": cevap and maskele(cevap.cevap),
            "mod": cevap and cevap.mod,
            "kaynaklar": [b.madde.no for b in cevap.kaynaklar] if cevap else [],
            "gecersiz_atiflar": cevap.gecersiz_atiflar if cevap else [],
            "model": cevap and cevap.model,
            "prompt_surumu": prompt_surumu(rag.SISTEM_PROMPTU),
            "girdi_token": cevap.girdi_token if cevap else 0,
            "cikti_token": cevap.cikti_token if cevap else 0,
            "maliyet_usd": cevap.maliyet_usd if cevap else 0.0,
            "sure_sn": round(cevap.sure_sn, 3) if cevap else None,
            "hata": _hata_adi(hata),
        }
    )


def oku(son: int = 50) -> list[dict[str, Any]]:
    """En yeni kayıt başta olmak üzere son izler."""
    yol = _yol()
    return _satirlar(yol)[-son:][::-1] if yol else []


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for k in oku(20):
        print(json.dumps(k, ensure_ascii=False))
