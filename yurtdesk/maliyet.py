"""İstek başına ve aylık maliyet tahmini.

Birim maliyetler tahmin değil, en yeni LLM eval çalıştırmasında ölçülen token maliyetidir. Kullanım ve zaman
kazancı ise varsayımdır; komut satırından değiştirilebilir.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Varsayim:
    ogrenci: int = 1000
    talep_kisi_ay: float = 2
    soru_kisi_ay: float = 5
    dakika_kazanc: float = 1.5  # talep başına: okuma, sınıflandırma ve deftere yazma yerine onay
    saatlik_usd: float = 6
    kurulum_usd: float = 300
    bakim_saat_ay: float = 4


def _en_yeni(klasor: Path, ad: str, komut: str) -> dict[str, Any]:
    dosyalar = sorted(klasor.glob(f"*_{ad}.json"))
    if not dosyalar:
        raise RuntimeError(f"{klasor} içinde LLM ölçümü yok. Önce çalıştırın: python -m yurtdesk.eval {komut}")
    return json.loads(dosyalar[-1].read_text(encoding="utf-8")) | {"_dosya": dosyalar[-1].name}


def birim_maliyetler(klasor: str | Path) -> dict[str, Any]:
    t = _en_yeni(Path(klasor), "ticket_llm", "ticket --yontem llm")
    r = _en_yeni(Path(klasor), "rag_llm", "rag --llm")
    return {
        "talep": t["toplam_maliyet_usd"] / max(1, t["n"] - t["hata"]),
        "soru": r["llm"]["toplam_maliyet_usd"] / max(1, len(r["ornekler"])),
        "kaynak": [t["_dosya"], r["_dosya"]],
    }


def hesapla(birim: dict[str, Any], v: Varsayim) -> dict[str, Any]:
    talep, soru = v.ogrenci * v.talep_kisi_ay, v.ogrenci * v.soru_kisi_ay
    model = talep * birim["talep"] + soru * birim["soru"]
    tasarruf = talep * v.dakika_kazanc / 60 * v.saatlik_usd
    bakim = v.bakim_saat_ay * v.saatlik_usd
    net = tasarruf - model - bakim
    return {
        "birim": birim,
        "varsayim": v,
        "talep_ay": talep,
        "soru_ay": soru,
        "model_ay": model,
        "tasarruf_ay": tasarruf,
        "bakim_ay": bakim,
        "net_ay": net,
        "geri_odeme_ay": v.kurulum_usd / net if net > 0 else None,
    }


def rapor_metni(r: dict[str, Any]) -> str:
    v, b = r["varsayim"], r["birim"]
    geri = f"{r['geri_odeme_ay']:.1f} ay" if r["geri_odeme_ay"] else "yok (net negatif)"
    return "\n".join(
        [
            f"## Maliyet ({v.ogrenci} öğrenci/ay)",
            "",
            "| kalem | değer |",
            "|---|---:|",
            f"| talep başına model maliyeti (ölçüm) | ${b['talep']:.5f} |",
            f"| yönetmelik sorusu başına (ölçüm) | ${b['soru']:.5f} |",
            f"| aylık model maliyeti ({r['talep_ay']:.0f} talep + {r['soru_ay']:.0f} soru) | ${r['model_ay']:.2f} |",
            f"| aylık bakım ({v.bakim_saat_ay:g} saat) | ${r['bakim_ay']:.2f} |",
            f"| aylık zaman tasarrufu ({v.dakika_kazanc:g} dk/talep) | ${r['tasarruf_ay']:.2f} |",
            f"| net | ${r['net_ay']:.2f} |",
            f"| geri ödeme (kurulum ${v.kurulum_usd:g}) | {geri} |",
            "",
            f"Ölçüm: {', '.join(b['kaynak'])}. Kullanım, süre ve ücret değerleri varsayımdır; yurtta ölçülmedi.",
        ]
    )
