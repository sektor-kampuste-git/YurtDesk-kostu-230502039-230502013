"""Sayfaların paylaştığı önbellekli kaynaklar ve küçük arayüz yardımcıları."""

from __future__ import annotations

import time
from pathlib import Path

import streamlit as st

from yurtdesk.ayarlar import hiz_siniri, llm_ayarli
from yurtdesk.depo import Durum, TalepDeposu, depo_olustur
from yurtdesk.extract import CikarimSonucu, ticket_cikar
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
def depo() -> TalepDeposu:
    return depo_olustur()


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


def cikar(metin: str) -> CikarimSonucu:
    baglanti = llm()
    if baglanti is None:
        return kural_ile_cikar(metin)
    ayarlar, istemci = baglanti
    return ticket_cikar(metin, istemci, ayarlar)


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
