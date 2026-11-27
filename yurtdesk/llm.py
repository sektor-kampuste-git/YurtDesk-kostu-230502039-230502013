"""Sağlayıcıdan bağımsız LLM istemcisi.

Tüm ayarlar ortam değişkenlerinden okunur; kodda hiçbir sağlayıcı veya anahtar gömülü değildir.
OpenAI uyumlu uç nokta sunan her sağlayıcıyla çalışır: Gemini, OpenRouter, Groq, Ollama.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv
from openai import OpenAI


@dataclass(frozen=True)
class LLMAyarlari:
    base_url: str
    api_key: str
    model: str
    fiyat_girdi_m: float = 0.0  # USD / 1M girdi tokenı
    fiyat_cikti_m: float = 0.0  # USD / 1M çıktı tokenı

    @classmethod
    def ortamdan(cls) -> "LLMAyarlari":
        load_dotenv()
        eksik = [k for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL") if not os.getenv(k)]
        if eksik:
            raise RuntimeError(
                f"Eksik ortam değişkeni: {', '.join(eksik)}. .env.example dosyasını .env olarak kopyalayın."
            )
        return cls(
            base_url=os.environ["LLM_BASE_URL"],
            api_key=os.environ["LLM_API_KEY"],
            model=os.environ["LLM_MODEL"],
            fiyat_girdi_m=float(os.getenv("LLM_PRICE_INPUT_PER_M", "0")),
            fiyat_cikti_m=float(os.getenv("LLM_PRICE_OUTPUT_PER_M", "0")),
        )

    def maliyet_usd(self, girdi_token: int, cikti_token: int) -> float:
        return (girdi_token * self.fiyat_girdi_m + cikti_token * self.fiyat_cikti_m) / 1_000_000


def istemci_olustur(ayarlar: LLMAyarlari) -> OpenAI:
    return OpenAI(base_url=ayarlar.base_url, api_key=ayarlar.api_key, timeout=30.0, max_retries=2)
