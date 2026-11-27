"""Çalışma zamanı ayarları: Streamlit secrets köprüsü, görevli şifresi, hız sınırı.

Streamlit Community Cloud ayarları `st.secrets` ile verir; paketin geri kalanı yalnızca ortam değişkeni okur.
Bu modül ikisini birleştirir, böylece `yurtdesk` paketi Streamlit'e bağımlı olmaz.
"""

from __future__ import annotations

import hmac
import os
import threading
import time
from collections import deque
from collections.abc import Mapping

from dotenv import load_dotenv

AKTARILAN_ANAHTARLAR = (
    "LLM_BASE_URL",
    "LLM_API_KEY",
    "LLM_MODEL",
    "LLM_PRICE_INPUT_PER_M",
    "LLM_PRICE_OUTPUT_PER_M",
    "DATABASE_URL",
    "GOREVLI_SIFRESI",
    "YURTDESK_SQLITE_YOLU",
    "LLM_DAKIKA_LIMIT",
    "LLM_GUNLUK_LIMIT",
)


def secretleri_ortama_aktar(secrets: Mapping) -> list[str]:
    """Bilinen anahtarları secrets'tan ortam değişkenine kopyalar; mevcut ortam değerini ezmez.

    Kopyalanan anahtar adlarını döndürür (değerleri asla döndürmez/loglamaz).
    """
    aktarilan = []
    try:
        for anahtar in AKTARILAN_ANAHTARLAR:
            if anahtar in secrets and not os.getenv(anahtar):
                os.environ[anahtar] = str(secrets[anahtar])
                aktarilan.append(anahtar)
    except Exception:  # noqa: BLE001 — secrets.toml yoksa Streamlit hata fırlatır; .env yeterli
        return aktarilan
    return aktarilan


def llm_ayarli() -> bool:
    load_dotenv()
    return all(os.getenv(k) for k in ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL"))


def sifre_dogru(girilen: str) -> bool:
    """Görevli şifresini sabit zamanlı karşılaştırır. Şifre tanımlı değilse panel kapalıdır."""
    beklenen = os.getenv("GOREVLI_SIFRESI", "")
    if not beklenen or not girilen:
        return False
    return hmac.compare_digest(girilen.encode("utf-8"), beklenen.encode("utf-8"))


class KayanPencere:
    """Süreç genelinde, iş parçacığı güvenli kayan pencere sayacı.

    Oturum başı sınır yeni bir tarayıcı oturumuyla atlatılabilir; bu sayaç tüm oturumlar arasında paylaşılır
    (Streamlit'te `st.cache_resource` ile tek örnek tutulur). Giriş denemesi kilidi ve LLM bütçesi için kullanılır.
    """

    def __init__(self, maks: int, pencere_sn: float):
        self.maks = maks
        self.pencere_sn = pencere_sn
        self._zamanlar: deque[float] = deque()
        self._kilit = threading.Lock()

    def _temizle(self, simdi: float) -> None:
        while self._zamanlar and self._zamanlar[0] <= simdi - self.pencere_sn:
            self._zamanlar.popleft()

    def dolu(self, simdi: float | None = None) -> bool:
        simdi = time.time() if simdi is None else simdi
        with self._kilit:
            self._temizle(simdi)
            return len(self._zamanlar) >= self.maks

    def ekle(self, simdi: float | None = None) -> None:
        simdi = time.time() if simdi is None else simdi
        with self._kilit:
            self._zamanlar.append(simdi)

    def dene(self, simdi: float | None = None) -> bool:
        """Yer varsa kaydı ekleyip True döndürür (kontrol + ekleme atomik)."""
        simdi = time.time() if simdi is None else simdi
        with self._kilit:
            self._temizle(simdi)
            if len(self._zamanlar) >= self.maks:
                return False
            self._zamanlar.append(simdi)
            return True


def csv_guvenli(deger: object) -> object:
    """CSV/formül enjeksiyonunu önler: tablo programının formül sanacağı metinlerin başına ' ekler."""
    if deger is None:
        return ""
    if isinstance(deger, str) and deger.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + deger
    return deger


def hiz_siniri(zamanlar: list[float], simdi: float, pencere_sn: float = 60, maks: int = 5) -> tuple[bool, list[float]]:
    """Kayan pencere hız sınırı. (izin verildi mi, güncel zaman listesi) döndürür.

    Oturum başına uygulanır: model maliyetini ve kötüye kullanımı sınırlamak için.
    """
    guncel = [t for t in zamanlar if t > simdi - pencere_sn]
    if len(guncel) >= maks:
        return False, guncel
    return True, [*guncel, simdi]
