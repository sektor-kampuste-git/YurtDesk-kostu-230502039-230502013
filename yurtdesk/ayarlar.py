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
        # maxlen: yalnızca sayaç olarak kullanılan (ekle) pencerelerde bellek sınırsız büyümesin.
        self._zamanlar: deque[float] = deque(maxlen=max(maks, 1))
        self._kilit = threading.Lock()

    def sayi(self, simdi: float | None = None) -> int:
        simdi = time.time() if simdi is None else simdi
        with self._kilit:
            self._temizle(simdi)
            return len(self._zamanlar)

    def geri_al(self) -> None:
        """Son ayrılan yeri iade eder (iki pencereli atomik ayırmada ikincisi başarısız olursa)."""
        with self._kilit:
            if self._zamanlar:
                self._zamanlar.pop()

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


MIN_SIFRE_UZUNLUGU = 12


def sifre_yeterince_uzun(sifre: str) -> bool:
    return len(sifre) >= MIN_SIFRE_UZUNLUGU


class GirisKoruyucu:
    """Kaba kuvvet denemelerini **kilitlemeden** yavaşlatır.

    Sert küresel kilit, saldırganın birkaç yanlış denemeyle görevliyi dışarıda bırakmasına (DoS) yol açar.
    Bunun yerine hatalı deneme sayısına göre istemci başına üstel gecikme uygulanır; toplam hata çok artarsa
    herkese küçük bir ek gecikme eklenir. Doğru şifre hiçbir zaman reddedilmez, yalnızca geç cevaplanabilir.
    Asıl savunma güçlü şifredir (en az MIN_SIFRE_UZUNLUGU karakter): saniyede birkaç deneme ile kırılamaz.
    """

    def __init__(
        self,
        istemci_esigi: int = 3,
        pencere_sn: float = 300,
        maks_gecikme_sn: float = 30,
        kuresel_esik: int = 50,
        kuresel_gecikme_sn: float = 3,
        uyu=time.sleep,
        maks_istemci: int = 10_000,
    ):
        self.istemci_esigi = istemci_esigi
        self.pencere_sn = pencere_sn
        self.maks_gecikme_sn = maks_gecikme_sn
        self.kuresel_esik = kuresel_esik
        self.kuresel_gecikme_sn = kuresel_gecikme_sn
        self._uyu = uyu
        self._maks_istemci = maks_istemci
        self._istemciler: dict[str, KayanPencere] = {}
        self._kuresel = KayanPencere(maks=10_000, pencere_sn=pencere_sn)
        self._kilit = threading.Lock()

    def gecikme(self, anahtar: str, simdi: float | None = None) -> float:
        with self._kilit:
            pencere = self._istemciler.get(anahtar)
        n = pencere.sayi(simdi) if pencere else 0
        g = 0.0 if n < self.istemci_esigi else min(2.0 ** (n - self.istemci_esigi), self.maks_gecikme_sn)
        if self._kuresel.sayi(simdi) >= self.kuresel_esik:
            g = max(g, self.kuresel_gecikme_sn)
        return g

    def hata(self, anahtar: str, simdi: float | None = None) -> None:
        with self._kilit:
            if anahtar not in self._istemciler and len(self._istemciler) >= self._maks_istemci:
                # Bellek sınırı: penceresi boşalmış istemcileri at.
                for k in [k for k, p in self._istemciler.items() if p.sayi(simdi) == 0]:
                    del self._istemciler[k]
            pencere = self._istemciler.setdefault(anahtar, KayanPencere(maks=1_000, pencere_sn=self.pencere_sn))
        pencere.ekle(simdi)
        self._kuresel.ekle(simdi)

    def bekle(self, anahtar: str, simdi: float | None = None) -> float:
        g = self.gecikme(anahtar, simdi)
        if g:
            self._uyu(g)
        return g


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
