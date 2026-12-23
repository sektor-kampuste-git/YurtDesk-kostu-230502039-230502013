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
from dataclasses import dataclass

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
    "GUVENILIR_PROXY_SAYISI",
    "IZ_YOLU",
    "IZ_SAKLAMA_GUN",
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


BILINMEYEN_ISTEMCI = "bilinmeyen"


def istemci_ip(dogrudan_ip: str | None, x_forwarded_for: str | None, guvenilir_proxy: int = 0) -> str | None:
    """İstemcinin IP'si. `guvenilir_proxy` = önümüzdeki güvenilir vekil sunucu sayısı.

    0 ise `X-Forwarded-For` yok sayılır (istemci tarafından sahtelenebilir). N ise başlığa son N vekilin eklediği
    girdilerden en soldaki (sağdan N'inci) alınır; zincir daha kısaysa güvenilmez ve None döner.
    """
    if guvenilir_proxy <= 0:
        return dogrudan_ip or None
    zincir = [x.strip() for x in (x_forwarded_for or "").split(",") if x.strip()]
    return zincir[-guvenilir_proxy] if len(zincir) >= guvenilir_proxy else None


@dataclass(frozen=True)
class GirisKarari:
    izin: bool
    sebep: str = ""  # "istemci": bu IP sınırda · "yogun": ortak kova dolu (kısa süre sonra tekrar denenebilir)


class TokenKovasi:
    """Tek jetonlu, iş parçacığı güvenli kova: `aralik_sn` içinde en fazla bir izin verir. Uyutmaz; paralel istekler
    aynı anda gelse bile yalnızca biri geçer."""

    def __init__(self, aralik_sn: float):
        self.aralik_sn = aralik_sn
        self._son: float | None = None
        self._kilit = threading.Lock()

    def al(self, simdi: float | None = None) -> bool:
        simdi = time.time() if simdi is None else simdi
        with self._kilit:
            if self._son is not None and simdi - self._son < self.aralik_sn:
                return False
            self._son = simdi
            return True


class GirisKoruyucu:
    """Görevli girişi için kaba kuvvet koruması (uyutma yok, tüm sınırlar sert ve atomik).

    - **Tekil, bilinen IP:** pencere içinde en fazla `istemci_limiti` deneme; karar şifre kontrolünden ÖNCE alınır
      (paralel istekler de sayılır). Başarılı giriş o IP'nin sayacını sıfırlar.
    - **Kovalar:** IP bilinmiyorsa veya istemci tablosu aktif kayıtlarla doluysa deneme anonim kovadan; IP'si bilinen
      istemci küresel eşik aşıldığında ayrı bir kovadan geçer: `kova_araligi_sn` içinde en fazla 1 deneme
      (paralel istekler aşamaz). IP sınırına takılan denemeler küresel sayaca girmez.
    - IPv6 /56 olarak gruplanır (tek kullanıcıya verilen blok çok sayıda /64 içerir).
    - Bellek kesin sınırlı; penceresi dolmamış (aktif) kayıt asla atılmaz, böylece sayaç sıfırlatılamaz.

    Kaçınılmaz ödünleşim: kimliği belirlenemeyen istemcileri sınırlamak ile görevlinin her an girebilmesini garanti
    etmek ikinci bir doğrulama adımı olmadan birlikte sağlanamaz. Süren bir saldırıda ortak kovaya düşen görevli
    "sistem yoğun" yanıtı alabilir. Asıl savunma güçlü şifredir (en az MIN_SIFRE_UZUNLUGU karakter).
    """

    def __init__(
        self,
        istemci_limiti: int = 5,
        kuresel_limit: int = 200,
        pencere_sn: float = 300,
        kova_araligi_sn: float = 2.0,
        maks_istemci: int = 10_000,
    ):
        self.istemci_limiti = istemci_limiti
        self.pencere_sn = pencere_sn
        self._maks_istemci = maks_istemci
        self._istemciler: OrderedDict[str, KayanPencere] = OrderedDict()
        self._kuresel_limit = kuresel_limit
        self._kuresel = KayanPencere(maks=max(kuresel_limit * 2, 1), pencere_sn=pencere_sn)  # yalnızca sayaç
        # Ayrı kovalar: anonim (IP'si bilinmeyen) trafik, kimliği bilinen istemcilerin kovasını tüketemesin.
        # Her biri toplam hızın yarısını alır; ikisi birlikte yine `kova_araligi_sn` içinde en fazla 1 deneme.
        self._kova_anonim = TokenKovasi(kova_araligi_sn * 2)
        self._kova_kuresel = TokenKovasi(kova_araligi_sn * 2)
        self._kilit = threading.Lock()

    @staticmethod
    def anahtar_normalize(ip: str | None) -> str:
        try:
            adres = ipaddress.ip_address((ip or "").strip())
        except ValueError:
            return BILINMEYEN_ISTEMCI
        if adres.version == 6:
            return str(ipaddress.ip_network(f"{adres}/56", strict=False))
        return str(adres)

    def _pencere(self, anahtar: str, simdi: float | None) -> KayanPencere | None:
        """İstemcinin penceresi; tablo aktif kayıtlarla doluysa None (çağıran ortak kovaya düşer)."""
        with self._kilit:
            pencere = self._istemciler.get(anahtar)
            if pencere is not None:
                self._istemciler.move_to_end(anahtar)
                return pencere
            if len(self._istemciler) >= self._maks_istemci:
                # En eski kullanılan kayıt hâlâ aktifse hiçbir kayıt atılmaz (O(1) kontrol).
                en_eski_anahtar, en_eski = next(iter(self._istemciler.items()))
                if en_eski.sayi(simdi) > 0:
                    return None
                del self._istemciler[en_eski_anahtar]
            pencere = KayanPencere(maks=self.istemci_limiti, pencere_sn=self.pencere_sn)
            self._istemciler[anahtar] = pencere
            return pencere

    def karar(self, anahtar: str, simdi: float | None = None) -> GirisKarari:
        """Şifre kontrolünden önce çağrılır; izin yoksa deneme reddedilmelidir."""
        pencere = None if anahtar == BILINMEYEN_ISTEMCI else self._pencere(anahtar, simdi)
        if pencere is not None and not pencere.dene(simdi):
            # IP sınırına takılan deneme küresel sayaca girmez: kilitli bir IP herkesi kovaya itemesin.
            return GirisKarari(izin=False, sebep="istemci")

        kuresel_asildi = self._kuresel.sayi(simdi) >= self._kuresel_limit
        self._kuresel.ekle(simdi)

        if pencere is None:
            kova = self._kova_anonim  # IP bilinmiyor veya sayaç tablosu aktif kayıtlarla dolu
        elif kuresel_asildi:
            kova = self._kova_kuresel
        else:
            return GirisKarari(izin=True)
        if not kova.al(simdi):
            if pencere is not None:
                pencere.geri_al()  # kovaya takılan deneme istemcinin hakkını yemesin
            return GirisKarari(izin=False, sebep="yogun")
        return GirisKarari(izin=True)

    def basarili(self, anahtar: str) -> None:
        with self._kilit:
            self._istemciler.pop(anahtar, None)

    def kalan_sure(self, anahtar: str, simdi: float | None = None) -> float:
        """Bu IP'nin yeniden deneyebilmesine kalan saniye (sınırda değilse 0)."""
        with self._kilit:
            pencere = self._istemciler.get(anahtar)
        return pencere.kalan_sure(simdi) if pencere is not None else 0.0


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
