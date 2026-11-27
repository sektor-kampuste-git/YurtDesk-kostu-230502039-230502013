"""Kural tabanlı (anahtar kelime + düzenli ifade) ticket çıkarıcı.

İki amaca hizmet eder:
1. Eval'de LLM'in karşılaştırılacağı taban çizgisi: "LLM bu işe değiyor mu?" sorusunun cevabı.
2. Çevrimdışı mod: LLM ayarı yokken uygulama yine çalışır (demo, sağlayıcı kesintisi).

Bilerek basit tutuldu; olumsuzlama ("su akmıyor değil"), eş anlamlılar ve bağlam anlamaz.
"""

from __future__ import annotations

import re
import time

from .extract import CikarimSonucu, girdiyi_dogrula
from .schema import Kategori, Konum, Oncelik, Ticket

KURAL_MODEL_ADI = "kural-tabanlı"


def tr_kucuk(metin: str) -> str:
    """Türkçe kurallarına uygun küçük harf: I->ı, İ->i."""
    return metin.replace("I", "ı").replace("İ", "i").lower()


# Kök parçaları: Türkçe ekler yüzünden tam kelime yerine "içerir" eşleşmesi kullanılır.
_KATEGORI_KOKLERI: dict[Kategori, tuple[str, ...]] = {
    Kategori.TESISAT: (
        "musluk",
        "su ak",
        "sızın",
        "sızdır",
        "akıyor",
        "tıkan",
        "tıkalı",
        "lavabo",
        "tuvalet",
        "klozet",
        "sifon",
        "duş",
        "boru",
        "gider",
        "kalorifer",
        "petek",
        "ısıtma",
        "sıcak su",
        "su bas",
        "su yok",
        "rezervuar",
        "batarya",
        "gaz koku",
        "doğalgaz",
        "kombi",
    ),
    Kategori.ELEKTRIK: (
        "priz",
        "elektrik",
        "lamba",
        "ampul",
        "sigorta",
        "kıvılcım",
        "kablo",
        "ışık",
        "aydınlatma",
        "şalter",
        "floresan",
        "elektrikler",
    ),
    Kategori.INTERNET: ("wifi", "wi-fi", "internet", "modem", "ağa bağ", "bağlanamı", "bağlantı kop", "eduroam"),
    Kategori.TEMIZLIK: (
        "kirli",
        "çöp",
        "temizlen",
        "temizlik",
        "pis",
        "böcek",
        "hamamböce",
        "fare",
        "küf",
        "leke",
        "toz",
    ),
    Kategori.GURULTU: ("gürültü", "müzik", "bağır", "yüksek ses", "ses geliyor", "sesli", "parti", "matkap"),
}

_ACIL_KOKLERI = (
    "kıvılcım",
    "yanık koku",
    "duman",
    "yangın",
    "alev",
    "gaz koku",
    "su bas",
    "su basmış",
    "su bastı",
    "su baskın",
    "çarptı",
    "çarpıyor",
    "kilitli kal",
    "mahsur",
    "asansörde kal",
    "tavan çök",
    "tavandan su",
)
_DUSUK_KOKLERI = ("titri", "yanıp sön", "hafif", "biraz", "ara sıra", "çöp", "toz", "leke", "kirli", "müzik")

_BLOK = re.compile(r"\b([a-zçğıöşü])\s*-?\s*blo[kğ]", re.IGNORECASE)
_BLOK_2 = re.compile(r"\bblok\s*([a-z])\b", re.IGNORECASE)
_KAT = re.compile(r"\b(\d{1,2})\s*\.?\s*(?:'?(?:nci|ncı|üncü|uncu|inci|ıncı))?\s*kat")
_ZEMIN = re.compile(r"\bzemin\s*kat")
_ODA = (
    re.compile(r"\b(\d{1,4})\s*(?:numaralı|nolu|no'lu|no\.?|nl)\s*oda"),
    re.compile(r"\boda\s*(?:no|numarası|numaram|nr)?\s*[:.]?\s*(\d{1,4})\b"),
    re.compile(r"\b(\d{2,4})\s*(?:'?(?:de|da|te|ta|deki|daki|teki|taki))\b(?!\s*\.?\s*kat)"),
)


def _kategori_bul(kucuk: str) -> Kategori:
    puanlar = {k: sum(kok in kucuk for kok in kokler) for k, kokler in _KATEGORI_KOKLERI.items()}
    en_iyi = max(puanlar, key=lambda k: puanlar[k])  # eşitlikte sözlük sırası (tesisat önce) kazanır
    return en_iyi if puanlar[en_iyi] > 0 else Kategori.DIGER


def _oncelik_bul(kucuk: str, kategori: Kategori) -> tuple[Oncelik, str]:
    acil = [kok for kok in _ACIL_KOKLERI if kok in kucuk]
    if acil:
        return Oncelik.ACIL, f"Can/mal güvenliği riski belirtisi: '{acil[0]}'."
    if any(kok in kucuk for kok in _DUSUK_KOKLERI) or kategori in (Kategori.TEMIZLIK, Kategori.GURULTU):
        return Oncelik.DUSUK, "Konfor sorunu, güvenlik riski belirtisi yok."
    return Oncelik.NORMAL, "Günlük yaşamı aksatan sorun, güvenlik riski belirtisi yok."


def _konum_bul(kucuk: str) -> Konum:
    blok = None
    for desen in (_BLOK, _BLOK_2):
        m = desen.search(kucuk)
        if m and m.group(1).upper() in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            blok = m.group(1).upper()
            break

    kat = None
    if _ZEMIN.search(kucuk):
        kat = 0
    elif m := _KAT.search(kucuk):
        kat = int(m.group(1)) if int(m.group(1)) <= 20 else None

    oda = None
    for desen in _ODA:
        if m := desen.search(kucuk):
            oda = m.group(1)
            break
    return Konum(blok=blok, kat=kat, oda=oda)


def _ozet(metin: str) -> str:
    temiz = " ".join(metin.split()).strip(" !?.")
    temiz = temiz[:1].upper() + temiz[1:]
    if len(temiz) > 197:
        temiz = temiz[:197].rsplit(" ", 1)[0] + "…"
    return temiz if len(temiz) >= 5 else f"Talep: {temiz}"


def kural_ile_cikar(metin: str) -> CikarimSonucu:
    """LLM kullanmadan, anahtar kelimelerle bir Ticket üretir. Arayüzü `ticket_cikar` ile aynıdır."""
    baslangic = time.perf_counter()
    temiz = girdiyi_dogrula(metin)
    kucuk = tr_kucuk(temiz)
    kategori = _kategori_bul(kucuk)
    oncelik, gerekce = _oncelik_bul(kucuk, kategori)
    ticket = Ticket(kategori=kategori, oncelik=oncelik, konum=_konum_bul(kucuk), ozet=_ozet(temiz), gerekce=gerekce)
    return CikarimSonucu(
        ticket=ticket,
        model=KURAL_MODEL_ADI,
        girdi_token=0,
        cikti_token=0,
        maliyet_usd=0.0,
        sure_sn=time.perf_counter() - baslangic,
        deneme_sayisi=1,
    )
