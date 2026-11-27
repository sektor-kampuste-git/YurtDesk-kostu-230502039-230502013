"""Çalışma zamanı ayarları: Streamlit secrets köprüsü, görevli şifresi, hız sınırı.

Streamlit Community Cloud ayarları `st.secrets` ile verir; paketin geri kalanı yalnızca ortam değişkeni okur.
Bu modül ikisini birleştirir, böylece `yurtdesk` paketi Streamlit'e bağımlı olmaz.
"""

from __future__ import annotations

import hmac
import ipaddress
import os
import threading
import time
from collections import OrderedDict, deque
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

    def kalan_sure(self, simdi: float | None = None) -> float:
        """Pencere doluysa yeni bir yer açılmasına kalan saniye; değilse 0."""
        simdi = time.time() if simdi is None else simdi
        with self._kilit:
            self._temizle(simdi)
            if len(self._zamanlar) < self.maks:
                return 0.0
            return self._zamanlar[0] + self.pencere_sn - simdi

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
    """Görevli girişi için kaba kuvvet koruması.

    - **IP başına sert sınır:** pencere içinde `istemci_limiti` denemeden sonra o IP reddedilir (uyutma yok;
      sunucu iş parçacığı meşgul edilmez). Hak şifre kontrolünden ÖNCE alınır: paralel istekler de sayılır.
    - **Küresel sınır:** çok sayıda IP'den dağıtık denemeye karşı. Yüksek tutulur; aşılırsa herkes geçici olarak
      reddedilir (bilinen ödünleşim: saldırganın görevliyi dışarıda bırakması için ~limit/istemci_limiti farklı IP
      gerekir; uygulamayı yeniden başlatmak sayaçları sıfırlar).
    - Başarılı giriş o IP'nin sayacını sıfırlar. IPv6 adresleri /64 bloğu olarak gruplanır.
    - Bellek: en fazla `maks_istemci` kayıt; dolunca en eski kullanılan (LRU) atılır.
    Asıl savunma güçlü şifredir (en az MIN_SIFRE_UZUNLUGU karakter).
    """

    def __init__(
        self,
        istemci_limiti: int = 5,
        kuresel_limit: int = 200,
        pencere_sn: float = 300,
        maks_istemci: int = 10_000,
    ):
        self.istemci_limiti = istemci_limiti
        self.pencere_sn = pencere_sn
        self._maks_istemci = maks_istemci
        self._istemciler: OrderedDict[str, KayanPencere] = OrderedDict()
        self._kuresel = KayanPencere(maks=kuresel_limit, pencere_sn=pencere_sn)
        self._kilit = threading.Lock()

    @staticmethod
    def anahtar_normalize(ip: str | None) -> str:
        try:
            adres = ipaddress.ip_address((ip or "").strip())
        except ValueError:
            return "bilinmeyen"
        if adres.version == 6:
            return str(ipaddress.ip_network(f"{adres}/64", strict=False))
        return str(adres)

    def _pencere(self, anahtar: str) -> KayanPencere:
        with self._kilit:
            pencere = self._istemciler.get(anahtar)
            if pencere is not None:
                self._istemciler.move_to_end(anahtar)
                return pencere
            while len(self._istemciler) >= self._maks_istemci:
                self._istemciler.popitem(last=False)
            pencere = KayanPencere(maks=self.istemci_limiti, pencere_sn=self.pencere_sn)
            self._istemciler[anahtar] = pencere
            return pencere

    def deneme_hakki_al(self, anahtar: str, simdi: float | None = None) -> bool:
        """Şifre kontrolünden önce çağrılır. False ise deneme reddedilmelidir."""
        pencere = self._pencere(anahtar)
        if not pencere.dene(simdi):
            return False
        if not self._kuresel.dene(simdi):
            pencere.geri_al()
            return False
        return True

    def basarili(self, anahtar: str) -> None:
        with self._kilit:
            self._istemciler.pop(anahtar, None)

    def kalan_sure(self, anahtar: str, simdi: float | None = None) -> float:
        """Bu IP'nin yeniden deneyebilmesine kalan saniye (sınırda değilse 0)."""
        with self._kilit:
            pencere = self._istemciler.get(anahtar)
        if pencere is None:
            return 0.0
        return pencere.kalan_sure(simdi)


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
