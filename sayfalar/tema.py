"""Arayüzün görsel dili: emaye kapı plakası, durum adımları ve ortak CSS.

Buradaki işlevler yalnızca HTML metni üretir (Streamlit çağırmaz). Öğrenciden veya modelden gelen her metin
`escape` ile kaçışlanır; hiçbir kullanıcı girdisi HTML/Markdown olarak yorumlanmaz.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from html import escape

from yurtdesk.depo import ACIK_DURUMLAR, Durum
from yurtdesk.schema import Konum, Oncelik, Ticket

ACIL_SURE_SINIRI = timedelta(hours=1)  # yönetmelik: acil arızalara en geç 1 saat içinde müdahale edilir

CSS = """
<style>
.stApp {
  --yd-kobalt: light-dark(#17408B, #2854AB);
  --yd-emaye: #F6F9FF;
  --yd-yazi: light-dark(#14203A, #E8EDF7);
  --yd-soluk: light-dark(#51607A, #A9B5CA);
  --yd-cizgi: light-dark(#B9C5DA, #4A5A77);
  --yd-acil: light-dark(#B3121D, #C9303A);
  --yd-tamam: light-dark(#1B6B45, #6FD3A2);
}
.stMainBlockContainer, [data-testid="stBottomBlockContainer"] { max-width: 1120px; }
[class*="st-key-kart"] { background: light-dark(#FFFFFF, #1B263B); }
[data-testid="stButtonGroup"] [aria-checked="true"], [data-testid="stButtonGroup"] [aria-checked="true"] p {
  color: light-dark(#17408B, #BCD2FF) !important;
}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: var(--yd-soluk); opacity: 1; }

.yd-plaka {
  flex: none; box-sizing: border-box; width: 116px; min-height: 78px; padding: 8px 6px;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  background: var(--yd-kobalt); color: var(--yd-emaye); border-radius: 8px;
  outline: 1.5px solid var(--yd-emaye); outline-offset: -5px; text-align: center;
}
.yd-plaka b { font: 600 32px/1 "Barlow Semi Condensed", "Arial Narrow", sans-serif; white-space: nowrap; }
.yd-plaka span { font-size: 14px; line-height: 1.3; }
.yd-plaka-bos { background: none; color: var(--yd-soluk); outline: 1.5px dashed var(--yd-cizgi); }

.yd-talep { display: flex; gap: 18px; align-items: center; color: var(--yd-yazi); }
.yd-talep p { margin: 0; }
.yd-ozet { font-size: 18px; font-weight: 500; line-height: 1.35; overflow-wrap: anywhere; }
.yd-bilgi { display: flex; flex-wrap: wrap; gap: 4px 14px; margin-top: 6px !important; font-size: 15px;
  color: var(--yd-soluk); }
.yd-acil { background: var(--yd-acil); color: #fff; font-weight: 500; letter-spacing: .03em;
  padding: 0 8px; border-radius: 4px; }
.yd-gecikti { color: light-dark(#B3121D, #FF9A9F); font-weight: 600; }

.yd-adimlar { display: flex; list-style: none; font-size: 15px; color: var(--yd-soluk);
  margin: 14px 0 0 !important; padding: 0 !important; }
.yd-adimlar li { flex: 1; margin: 0 !important; padding: 8px 8px 0 0 !important;
  border-top: 3px solid var(--yd-cizgi); }
.yd-adimlar .tamam { border-color: var(--yd-tamam); color: var(--yd-yazi); }
.yd-adimlar .red { border-color: var(--yd-acil); }
.yd-adimlar [aria-current] { font-weight: 600; }

.yd-cevap { margin: 0; line-height: 1.6; color: var(--yd-yazi); white-space: pre-wrap; overflow-wrap: anywhere; }
.yd-mesaj { margin: 0; padding: 2px 0 2px 14px; border-left: 3px solid var(--yd-cizgi); color: var(--yd-yazi);
  white-space: pre-wrap; overflow-wrap: anywhere; }

@media (max-width: 640px) {
  .yd-talep { gap: 12px; align-items: flex-start; }
  .yd-plaka { width: 88px; min-height: 66px; }
  .yd-plaka b { font-size: 25px; }
}
</style>
"""


def bas_harf(metin: str) -> str:
    """İlk harfi Türkçe kurala göre büyütür ("internet" -> "İnternet")."""
    return metin[:1].replace("i", "İ").upper() + metin[1:]


def gecen_sure(an: datetime, simdi: datetime) -> str:
    dakika = int((simdi - an).total_seconds() // 60)
    if dakika < 1:
        return "az önce"
    if dakika < 60:
        return f"{dakika} dakika önce"
    if dakika < 24 * 60:
        return f"{dakika // 60} saat önce"
    return f"{dakika // (24 * 60)} gün önce"


def gecikti_mi(oncelik: Oncelik, durum: Durum, olusturma: datetime, simdi: datetime) -> bool:
    # `is` değil `==`: Streamlit modülleri yeniden yükleyince Enum sınıfının kimliği değişir, değeri değişmez.
    return oncelik == Oncelik.ACIL and durum in ACIK_DURUMLAR and simdi - olusturma > ACIL_SURE_SINIRI


def plaka_html(k: Konum) -> str:
    """Konumu kapı plakası olarak çizer: büyük satır oda/blok, küçük satır kat."""
    kat = None if k.kat is None else ("zemin kat" if k.kat == 0 else f"{k.kat}. kat")
    if k.oda:
        buyuk, kucuk = f"{k.blok} {k.oda}" if k.blok else k.oda, kat or "oda"
    elif k.blok:
        buyuk, kucuk = k.blok, kat or "blok"
    elif k.kat is not None:
        buyuk, kucuk = str(k.kat), "zemin kat" if k.kat == 0 else "kat"
    else:
        return '<div class="yd-plaka yd-plaka-bos"><span>konum yok</span></div>'
    return f'<div class="yd-plaka"><b>{escape(buyuk)}</b><span>{escape(kucuk)}</span></div>'


def talep_html(t: Ticket, zaman: str = "", *, no: int | None = None, gecikti: bool = False, ek: str = "") -> str:
    """Plaka + özet + öncelik/kategori/zaman satırı. `ek` güvenilir HTML'dir (ör. `adimlar_html`)."""
    acil = t.oncelik == Oncelik.ACIL
    oncelik = '<span class="yd-acil">Acil</span>' if acil else f"<span>{bas_harf(t.oncelik.value)} öncelik</span>"
    bilgiler = [oncelik, f"<span>{bas_harf(t.kategori.value)}</span>"]
    if no is not None:
        bilgiler.append(f"<span>No {no}</span>")
    if zaman:
        sinif = ' class="yd-gecikti"' if gecikti else ""
        bilgiler.append(f"<span{sinif}>{escape(zaman)}</span>")
    if gecikti:
        bilgiler.append('<span class="yd-gecikti">1 saat sınırı aşıldı</span>')
    return (
        f'<div class="yd-talep">{plaka_html(t.konum)}<div><p class="yd-ozet">{escape(t.ozet)}</p>'
        f'<p class="yd-bilgi">{"".join(bilgiler)}</p></div></div>{ek}'
    )


def adimlar_html(durum: Durum) -> str:
    """Talebin geçtiği adımlar; bulunulan adım `aria-current` ile işaretlenir."""
    if durum == Durum.REDDEDILDI:
        adimlar, bulunulan = ["Gönderildi", "Reddedildi"], 1
    else:
        adimlar = ["Gönderildi", "Onaylandı", "Çözüldü"]
        bulunulan = {Durum.BEKLEMEDE: 0, Durum.ONAYLANDI: 1, Durum.COZULDU: 2}[durum]
    parcalar = []
    for i, ad in enumerate(adimlar):
        sinif = ("tamam" if i <= bulunulan else "") + (" red" if ad == "Reddedildi" else "")
        konum = ' aria-current="step"' if i == bulunulan else ""
        parcalar.append(f'<li class="{sinif}"{konum}>{ad}</li>')
    return f'<ol class="yd-adimlar">{"".join(parcalar)}</ol>'


def cevap_html(metin: str) -> str:
    """Model cevabı düz metindir; Markdown çizilseydi gizlenen bir talimat tıklanabilir bağlantı üretebilirdi."""
    return f'<p class="yd-cevap">{escape(metin)}</p>'


def mesaj_html(metin: str) -> str:
    return f'<p class="yd-mesaj">{escape(metin)}</p>'
