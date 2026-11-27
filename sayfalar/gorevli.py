"""Görevli paneli: talepleri filtrele, modelin önerisini düzelt, onayla / reddet / çözüldü işaretle."""

from __future__ import annotations

import csv
import io
import os

import streamlit as st
from pydantic import ValidationError

from sayfalar.ortak import DURUM_ROZET, ONCELIK_ROZET, depo, giris_koruyucu, istemci_anahtari, konum_metni
from yurtdesk.ayarlar import MIN_SIFRE_UZUNLUGU, csv_guvenli, sifre_dogru, sifre_yeterince_uzun
from yurtdesk.depo import Durum, TalepKaydi
from yurtdesk.schema import Kategori, Oncelik, Ticket

st.markdown("### Görevli paneli")

# ---------------------------------------------------------------- giriş
if not st.session_state.get("gorevli_girisi"):
    tanimli = os.getenv("GOREVLI_SIFRESI", "")
    if not tanimli:
        st.error("Panel kapalı: `GOREVLI_SIFRESI` tanımlanmamış (.env veya Streamlit secrets).")
        st.stop()
    if not sifre_yeterince_uzun(tanimli):
        # Kaba kuvvete karşı asıl savunma şifre gücü; kısa şifreyle paneli açmayız.
        st.error(f"Panel kapalı: `GOREVLI_SIFRESI` en az {MIN_SIFRE_UZUNLUGU} karakter olmalı.")
        st.stop()
    koruyucu = giris_koruyucu()  # tüm oturumlarda ortak: yeni sekme açmak sınırı sıfırlamaz
    with st.form("giris"):
        sifre = st.text_input("Görevli şifresi", type="password")
        if st.form_submit_button("Giriş", type="primary"):
            istemci = istemci_anahtari()
            # Karar şifre kontrolünden ÖNCE alınır; böylece paralel istekler de sınıra sayılır.
            karar = koruyucu.karar(istemci)
            if not karar.izin and karar.sebep == "yogun":
                st.warning("Giriş sistemi şu an yoğun. Lütfen birkaç saniye sonra tekrar deneyin.")
            elif not karar.izin:
                dakika = max(1, round(koruyucu.kalan_sure(istemci) / 60))
                st.error(f"Çok fazla giriş denemesi yapıldı. Lütfen yaklaşık {dakika} dakika sonra tekrar deneyin.")
            elif sifre_dogru(sifre):
                koruyucu.basarili(istemci)
                st.session_state.gorevli_girisi = True
                st.rerun()
            else:
                st.error("Şifre hatalı.")
    st.stop()

if st.sidebar.button("Çıkış yap"):
    st.session_state.gorevli_girisi = False
    st.rerun()

d = depo()

# ---------------------------------------------------------------- özet
ist = d.istatistik()
m = st.columns(5)
m[0].metric("Bekleyen", ist.durumlara_gore[Durum.BEKLEMEDE])
m[1].metric("Açık acil", ist.acik_acil)
m[2].metric("Çözülen", ist.durumlara_gore[Durum.COZULDU])
m[3].metric("Düzeltilen", f"{ist.duzeltilen}/{ist.toplam}", help="Görevlinin model önerisini değiştirdiği talepler")
m[4].metric("Maliyet", f"${ist.toplam_maliyet_usd:.3f}", help="Tüm taleplerin toplam model maliyeti (USD)")
if ist.acik_acil:
    st.error(f"🔴 {ist.acik_acil} açık acil talep var. Acil arızalara en geç 1 saat içinde müdahale edilmelidir.")

# ---------------------------------------------------------------- filtreler
f1, f2, f3 = st.columns(3)
durum_sec = f1.selectbox("Durum", ["tümü", *[x.value for x in Durum]], index=1)
oncelik_sec = f2.selectbox("Öncelik", ["tümü", *[x.value for x in Oncelik]])
kategori_sec = f3.selectbox("Kategori", ["tümü", *[x.value for x in Kategori]])

kayitlar = d.listele(
    durum=None if durum_sec == "tümü" else Durum(durum_sec),
    oncelik=None if oncelik_sec == "tümü" else Oncelik(oncelik_sec),
    kategori=None if kategori_sec == "tümü" else kategori_sec,
)


def _satir(k: TalepKaydi) -> dict:
    t = k.ticket
    return {
        "No": k.id,
        "Öncelik": ONCELIK_ROZET[t.oncelik],
        "Kategori": t.kategori.value,
        "Konum": konum_metni(t.konum),
        "Özet": t.ozet,
        "Durum": DURUM_ROZET[k.durum],
        "Düzeltildi": "✏️" if k.duzeltildi else "",
        "Oluşturma": k.olusturma.astimezone().strftime("%d.%m.%Y %H:%M"),
    }


if not kayitlar:
    st.info("Bu filtreye uyan talep yok.")
    st.stop()

olay = st.dataframe(
    [_satir(k) for k in kayitlar],
    width="stretch",
    hide_index=True,
    on_select="rerun",
    selection_mode="single-row",
    # Karar sonrası anahtar değişir: liste küçülünce eski satır indeksi başka bir talebi seçmesin.
    key=f"talep_tablosu_{st.session_state.setdefault('tablo_surumu', 0)}",
)
secili_satir = olay.selection.rows[0] if olay.selection.rows else None


def _csv(kayitlar: list[TalepKaydi]) -> bytes:
    tampon = io.StringIO()
    yazici = csv.writer(tampon)
    yazici.writerow(["id", "olusturma", "durum", "kategori", "oncelik", "blok", "kat", "oda", "metin", "ozet",
                     "gerekce", "duzeltildi", "gorevli_notu", "model", "maliyet_usd"])  # fmt: skip
    for k in kayitlar:
        t = k.ticket
        hucreler = [k.id, k.olusturma.isoformat(), k.durum.value, t.kategori.value, t.oncelik.value,
                    t.konum.blok, t.konum.kat, t.konum.oda, k.metin, t.ozet, t.gerekce, k.duzeltildi,
                    k.gorevli_notu, k.model, f"{k.maliyet_usd:.6f}"]  # fmt: skip
        # Öğrenci metni "=HYPERLINK(...)" gibi bir formülle başlayabilir: Excel'de çalışmasın.
        yazici.writerow([csv_guvenli(h) for h in hucreler])
    return tampon.getvalue().encode("utf-8-sig")  # Excel Türkçe karakterleri doğru açsın


st.download_button("Listeyi CSV indir", _csv(kayitlar), "yurtdesk_talepler.csv", "text/csv")

if secili_satir is None:
    st.caption("Ayrıntı ve düzenleme için tablodan bir talep seçin.")
    st.stop()

# ---------------------------------------------------------------- ayrıntı ve karar
k = kayitlar[secili_satir]
t = k.ticket
st.divider()
st.markdown(f"#### Talep #{k.id} · {DURUM_ROZET[k.durum]}")
st.markdown("**Öğrencinin mesajı**")
st.code(k.metin, language=None, wrap_lines=True)
if k.duzeltildi:
    mt = k.model_ticket
    st.caption(f"Modelin orijinal önerisi: {mt.kategori.value} · {mt.oncelik.value} · {konum_metni(mt.konum)}")
st.caption(f"Sınıflandıran: {k.model} · ${k.maliyet_usd:.6f} · {k.sure_sn:.1f} sn")

with st.form(f"duzenle_{k.id}"):
    c1, c2 = st.columns(2)
    kategori = c1.selectbox("Kategori", [x.value for x in Kategori], index=list(Kategori).index(t.kategori))
    oncelik = c2.selectbox("Öncelik", [x.value for x in Oncelik], index=list(Oncelik).index(t.oncelik))
    c3, c4, c5 = st.columns(3)
    blok = c3.text_input("Blok", t.konum.blok or "", max_chars=8)
    kat = c4.number_input("Kat", min_value=0, max_value=20, value=t.konum.kat, step=1)
    oda = c5.text_input("Oda", t.konum.oda or "", max_chars=4)
    ozet = st.text_input("Özet", t.ozet, max_chars=200)
    gerekce = st.text_input("Öncelik gerekçesi", t.gerekce or "", max_chars=300)
    notu = st.text_area("Görevli notu (öğrenci görür)", k.gorevli_notu or "", max_chars=500)
    b1, b2, b3 = st.columns(3)
    karar = None
    if b1.form_submit_button("🔧 Onayla", type="primary", width="stretch"):
        karar = Durum.ONAYLANDI
    if b2.form_submit_button("✅ Çözüldü", width="stretch"):
        karar = Durum.COZULDU
    if b3.form_submit_button("✖️ Reddet", width="stretch"):
        karar = Durum.REDDEDILDI

if karar is not None:
    try:
        yeni = Ticket.model_validate(
            {
                "kategori": kategori,
                "oncelik": oncelik,
                "konum": {"blok": blok or None, "kat": kat, "oda": oda or None},
                "ozet": ozet,
                "gerekce": gerekce or None,
            }
        )
    except ValidationError as e:
        st.error("Kaydedilemedi: " + "; ".join(hata["msg"] for hata in e.errors()))
    else:
        d.guncelle(k.id, ticket=yeni, durum=karar, gorevli_notu=notu)
        st.session_state.tablo_surumu += 1
        st.toast(f"Talep #{k.id}: {karar.value}", icon="✅")
        st.rerun()
