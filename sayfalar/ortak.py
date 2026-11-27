"""Sayfaların paylaştığı önbellekli kaynaklar ve küçük arayüz yardımcıları."""

from __future__ import annotations

import os
import time
from pathlib import Path

import streamlit as st

from yurtdesk.ayarlar import GirisKoruyucu, KayanPencere, hiz_siniri, istemci_ip, llm_ayarli
from yurtdesk.depo import Durum, TalepDeposu, depo_olustur
from yurtdesk.extract import ButceHatasi, CikarimSonucu, girdiyi_dogrula, ticket_cikar
from yurtdesk.kural import kural_ile_cikar
from yurtdesk.llm import LLMAyarlari, istemci_olustur
from yurtdesk.rag import BM25Indeks, belgeleri_yukle
from yurtdesk.schema import Konum, Oncelik

KOK = Path(__file__).resolve().parent.parent
ONCELIK_ROZET = {Oncelik.ACIL: "🔴 acil", Oncelik.NORMAL: "🟠 normal", Oncelik.DUSUK: "🟢 düşük"}
DURUM_ROZET = {
    Durum.BEKLEMEDE: "⏳ beklemede",
    Durum.ONAYLANDI: "🔧 onaylandı",
    Durum.REDDEDILDI: "✖️ reddedildi",
    Durum.COZULDU: "✅ çözüldü",
}


def konum_metni(k: Konum) -> str:
    parcalar = [
        k.blok and f"{k.blok} blok",
        k.kat is not None and f"{k.kat}. kat",
        k.oda and f"oda {k.oda}",
    ]
    return " · ".join(p for p in parcalar if p) or "konum belirtilmemiş"


@st.cache_resource(show_spinner=False)
def _depo() -> TalepDeposu:
    return depo_olustur()


def depo() -> TalepDeposu:
    """Depoyu döndürür; bağlantı kurulamazsa anlaşılır bir hata gösterip sayfayı durdurur."""
    try:
        return _depo()
    except Exception as e:  # noqa: BLE001 — yanlış DATABASE_URL, ağ, yetki...
        st.error(f"Veritabanına bağlanılamadı ({type(e).__name__}). `DATABASE_URL` ayarını kontrol edin.")
        st.stop()


@st.cache_resource(show_spinner=False)
def llm() -> tuple[LLMAyarlari, object] | None:
    """LLM ayarlıysa (ayarlar, istemci); değilse None (çevrimdışı mod)."""
    if not llm_ayarli():
        return None
    ayarlar = LLMAyarlari.ortamdan()
    return ayarlar, istemci_olustur(ayarlar)


@st.cache_resource(show_spinner=False)
def yonetmelik() -> BM25Indeks:
    return BM25Indeks(belgeleri_yukle(KOK / "belgeler"))


@st.cache_resource(show_spinner=False)
def giris_koruyucu() -> GirisKoruyucu:
    """Tüm oturumlarda paylaşılır: IP başına ve küresel deneme sınırı (yeni sekme açmak sınırı sıfırlamaz)."""
    return GirisKoruyucu()


def istemci_anahtari() -> str:
    """Giriş korumasının anahtarı: istemci IP'si (bilinmiyorsa ortak bir anahtar; o zaman da yalnızca gecikir)."""
    dogrudan = getattr(st.context, "ip_address", None)
    try:
        xff = st.context.headers.get("X-Forwarded-For")
    except Exception:  # noqa: BLE001 — başlıklara erişilemeyen çalıştırma ortamları (testler)
        xff = None
    ip = istemci_ip(
        dogrudan if isinstance(dogrudan, str) else None,
        xff if isinstance(xff, str) else None,
        guvenilir_proxy=int(os.getenv("GUVENILIR_PROXY_SAYISI", "0") or 0),
    )
    return GirisKoruyucu.anahtar_normalize(ip)


@st.cache_resource(show_spinner=False)
def _llm_butceleri() -> tuple[KayanPencere, KayanPencere]:
    dakika = int(os.getenv("LLM_DAKIKA_LIMIT", "30"))
    gun = int(os.getenv("LLM_GUNLUK_LIMIT", "1000"))
    return KayanPencere(dakika, 60), KayanPencere(gun, 86_400)


def llm_butcesi_al() -> bool:
    """Süreç genelindeki bütçeden **tek bir API çağrısı** için yer ayırır (her iki pencerede atomik).

    `ticket_cikar` ve `cevapla` bunu her gerçek çağrıdan önce (yeniden denemeler dahil) çağırır.
    """
    dakika, gun = _llm_butceleri()
    if not gun.dene():
        return False
    if not dakika.dene():
        gun.geri_al()
        return False
    return True


def cikar(metin: str) -> CikarimSonucu:
    girdiyi_dogrula(metin)  # geçersiz girdi model çağrısına ulaşmasın
    baglanti = llm()
    if baglanti is None:
        return kural_ile_cikar(metin)
    ayarlar, istemci = baglanti
    try:
        return ticket_cikar(metin, istemci, ayarlar, butce=llm_butcesi_al)
    except ButceHatasi:
        st.info("Sistem şu an yoğun; talebiniz geçici olarak kural tabanlı sınıflandırıldı.")
        return kural_ile_cikar(metin)


def mod_bilgisi() -> None:
    if llm() is None:
        st.caption("⚙️ Çevrimdışı mod: model ayarı yok, kural tabanlı sınıflandırma kullanılıyor.")


def hiz_izni(anahtar: str, maks: int = 5, pencere_sn: int = 60) -> bool:
    """Oturum başına kayan pencere sınırı; aşılırsa kullanıcıya uyarı gösterir."""
    izin, zamanlar = hiz_siniri(st.session_state.get(anahtar, []), time.time(), pencere_sn, maks)
    st.session_state[anahtar] = zamanlar
    if not izin:
        st.warning(f"Çok sık istek gönderdiniz. Lütfen biraz bekleyin (en fazla {maks} istek / {pencere_sn} sn).")
    return izin
