"""Görevli paneli: talep kuyruğu, tek tıkla karar, modelin önerisini düzeltme ve CSV dışa aktarma."""

from __future__ import annotations

import csv
import io
import os
from datetime import UTC, datetime

import streamlit as st
from pydantic import ValidationError

from sayfalar.ortak import depo, giris_koruyucu, istemci_anahtari, konum_metni
from sayfalar.tema import bas_harf, gecen_sure, gecikti_mi, mesaj_html, talep_html
from yurtdesk.ayarlar import MIN_SIFRE_UZUNLUGU, csv_guvenli, sifre_dogru, sifre_yeterince_uzun
from yurtdesk.depo import CakismaHatasi, Durum, TalepKaydi
from yurtdesk.iz import oku as izleri_oku
from yurtdesk.schema import Kategori, Oncelik, Ticket

SAYFA_BOYU = 20
IZ_ALANLARI = ("zaman", "olay", "girdi", "cikti", "model", "prompt_surumu", "maliyet_usd", "sure_sn", "hata")
TUMU = "tümü"
DURUM_ADI = {
    Durum.BEKLEMEDE.value: "Bekleyen",
    Durum.ONAYLANDI.value: "Onaylanan",
    Durum.COZULDU.value: "Çözülen",
    Durum.REDDEDILDI.value: "Reddedilen",
    TUMU: "Tümü",
}
# Kuyrukta tek tıkla atılabilen sonraki adım: (düğme, yeni durum, ikon)
SONRAKI_ADIM = {
    Durum.BEKLEMEDE: ("Onayla", Durum.ONAYLANDI, ":material/check:"),
    Durum.ONAYLANDI: ("Çözüldü", Durum.COZULDU, ":material/done_all:"),
}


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


def _bildir(talep_id: int, durum: Durum) -> None:
    st.toast(f"{talep_id} numaralı talep {durum.value}.", icon=":material/check_circle:")


def _hizli_karar(k: TalepKaydi, yeni: Durum) -> None:
    """Öneriyi değiştirmeden bir sonraki duruma geçirir. Başka bir görevli araya girdiyse üzerine yazmaz."""
    try:
        depo().guncelle(
            k.id, ticket=k.ticket, durum=yeni, gorevli_notu=k.gorevli_notu, beklenen_guncelleme=k.guncelleme
        )  # fmt: skip
    except (CakismaHatasi, KeyError):
        st.toast(f"{k.id} numaralı talebi başka bir görevli güncelledi; liste yenilendi.", icon=":material/sync:")
    else:
        _bildir(k.id, yeni)


def _ac_kapat(k: TalepKaydi) -> None:
    acik = st.session_state.get("acik_talep") == k.id
    st.session_state.acik_talep = None if acik else k.id
    st.session_state.acik_surum = None if acik else k.guncelleme  # görevlinin gördüğü sürüm


def _basa_don() -> None:
    st.session_state.gosterilen = SAYFA_BOYU


def _daha_fazla() -> None:
    st.session_state.gosterilen += SAYFA_BOYU


def _cikis() -> None:
    st.session_state.gorevli_girisi = False


def _ayrinti(k: TalepKaydi) -> None:
    """Öğrencinin mesajı ve düzeltme formu."""
    t = k.ticket
    st.markdown("**Öğrencinin mesajı**")
    st.html(mesaj_html(k.metin))
    if k.duzeltildi:
        mt = k.model_ticket
        st.caption(f"İlk öneri: {mt.kategori.value}, {mt.oncelik.value} öncelik, {konum_metni(mt.konum)}")

    with st.form(f"duzenle_{k.id}", border=False):
        c1, c2 = st.columns(2)
        kategoriler, oncelikler = [x.value for x in Kategori], [x.value for x in Oncelik]
        kategori = c1.selectbox("Kategori", kategoriler, kategoriler.index(t.kategori.value), format_func=bas_harf)
        oncelik = c2.selectbox("Öncelik", oncelikler, oncelikler.index(t.oncelik.value), format_func=bas_harf)
        c3, c4, c5 = st.columns(3)
        blok = c3.text_input("Blok", t.konum.blok or "", max_chars=8)
        kat = c4.number_input("Kat (zemin 0)", min_value=0, max_value=20, value=t.konum.kat, step=1)
        oda = c5.text_input("Oda", t.konum.oda or "", max_chars=4)
        ozet = st.text_input("Özet", t.ozet, max_chars=200)
        gerekce = st.text_input("Öncelik gerekçesi (acil taleplerde zorunlu)", t.gerekce or "", max_chars=300)
        notu = st.text_area("Görevli notu (öğrenci görür)", k.gorevli_notu or "", max_chars=500, height=80)
        karar = None
        with st.container(horizontal=True):
            if st.form_submit_button("Kaydet ve onayla", type="primary", icon=":material/check:"):
                karar = Durum.ONAYLANDI
            if st.form_submit_button("Kaydet ve çözüldü say", icon=":material/done_all:"):
                karar = Durum.COZULDU
            if st.form_submit_button("Reddet", icon=":material/close:"):
                karar = Durum.REDDEDILDI
    st.caption(f"Sınıflandıran: {k.model}, \\${k.maliyet_usd:.6f}, {k.sure_sn:.1f} sn")

    if karar is None:
        return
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
        try:
            depo().guncelle(
                k.id, ticket=yeni, durum=karar, gorevli_notu=notu, beklenen_guncelleme=st.session_state.acik_surum
            )  # fmt: skip
        except (CakismaHatasi, KeyError):
            st.session_state.acik_surum = k.guncelleme  # form artık güncel hali gösteriyor
            st.warning("Siz düzenlerken başka bir görevli bu talebi güncelledi. Formu kontrol edip yeniden kaydedin.")
            return
        st.session_state.acik_talep = None
        _bildir(k.id, karar)
        st.rerun()


girisli = bool(st.session_state.get("gorevli_girisi"))
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    st.title("Görevli paneli", width="content")
    if girisli:
        st.button("Çıkış yap", icon=":material/logout:", type="tertiary", on_click=_cikis)

# ---------------------------------------------------------------- giriş
if not girisli:
    tanimli = os.getenv("GOREVLI_SIFRESI", "")
    if not tanimli:
        st.error("Panel kapalı: `GOREVLI_SIFRESI` tanımlanmamış (.env veya Streamlit secrets).")
        st.stop()
    if not sifre_yeterince_uzun(tanimli):
        # Kaba kuvvete karşı asıl savunma şifre gücü; kısa şifreyle paneli açmayız.
        st.error(f"Panel kapalı: `GOREVLI_SIFRESI` en az {MIN_SIFRE_UZUNLUGU} karakter olmalı.")
        st.stop()
    koruyucu = giris_koruyucu()  # tüm oturumlarda ortak: yeni sekme açmak sınırı sıfırlamaz
    with st.form("giris", width=420):
        sifre = st.text_input("Görevli şifresi", type="password")
        if st.form_submit_button("Giriş yap", type="primary"):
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

d = depo()

# ---------------------------------------------------------------- özet
ist = d.istatistik()
with st.container(horizontal=True, gap="medium", vertical_alignment="center"):
    st.metric("Bekleyen", ist.durumlara_gore[Durum.BEKLEMEDE], width="content")
    st.metric("Açık acil", ist.acik_acil, width="content")
    st.metric("Çözülen", ist.durumlara_gore[Durum.COZULDU], width="content")
    with st.popover("Model başarımı", icon=":material/insights:"):
        st.metric("Düzeltilen öneri", f"{ist.duzeltilen}/{ist.toplam}")
        st.metric("Toplam maliyet", f"${ist.toplam_maliyet_usd:.3f}")
    with st.popover("Model izleri", icon=":material/receipt_long:"):
        izler = izleri_oku(20)
        st.caption("Son 20 model çağrısı. Kişisel veriler gizlenir, kayıtlar 30 gün sonra silinir.")
        if izler:
            st.dataframe([{a: csv_guvenli(str(i.get(a))) for a in IZ_ALANLARI} for i in izler], hide_index=True)
        else:
            st.markdown("Henüz kayıt yok. Bir talep önizlenince burada görünür.")
if ist.acik_acil:
    st.error(
        f"{ist.acik_acil} açık acil talep var. Acil arızalara en geç 1 saat içinde müdahale edilmelidir.",
        icon=":material/emergency_home:",
    )

# ---------------------------------------------------------------- filtreler
f0, f1, f2 = st.columns([5, 2, 2])
durum_sec = f0.segmented_control(
    "Durum", list(DURUM_ADI), default=Durum.BEKLEMEDE.value, format_func=DURUM_ADI.get, required=True,
    key="durum_filtresi", on_change=_basa_don, wrap=True,
)  # fmt: skip
oncelik_sec = f1.selectbox("Öncelik", [TUMU, *[x.value for x in Oncelik]], format_func=bas_harf, on_change=_basa_don)
kategori_sec = f2.selectbox("Kategori", [TUMU, *[x.value for x in Kategori]], format_func=bas_harf, on_change=_basa_don)

kayitlar = d.listele(
    durum=None if durum_sec == TUMU else Durum(durum_sec),
    oncelik=None if oncelik_sec == TUMU else Oncelik(oncelik_sec),
    kategori=None if kategori_sec == TUMU else kategori_sec,
)
if not kayitlar:
    st.info("Bu filtreye uyan talep yok. Başka bir durum veya kategori seçin.", icon=":material/inbox:")
    st.stop()

# ---------------------------------------------------------------- kuyruk
gosterilen = st.session_state.setdefault("gosterilen", SAYFA_BOYU)
with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
    st.markdown(f"**{len(kayitlar)} talep**, acil olanlar önce", width="content")
    st.download_button(
        "CSV indir", _csv(kayitlar), "yurtdesk_talepler.csv", "text/csv", icon=":material/download:", type="tertiary"
    )

simdi = datetime.now(UTC)
for k in kayitlar[:gosterilen]:
    acik = st.session_state.get("acik_talep") == k.id
    with st.container(border=True, key=f"kart_{k.id}"):
        bilgi, dugmeler = st.columns([5, 2], vertical_alignment="center")
        gecikti = gecikti_mi(k.ticket.oncelik, k.durum, k.olusturma, simdi)
        bilgi.html(talep_html(k.ticket, gecen_sure(k.olusturma, simdi), no=k.id, gecikti=gecikti))
        if durum_sec == TUMU:
            dugmeler.caption(f"Durum: {k.durum.value}")
        with dugmeler.container(horizontal=True):
            if not acik and (adim := SONRAKI_ADIM.get(k.durum)):
                etiket, yeni_durum, ikon = adim
                st.button(
                    etiket, key=f"hizli_{k.id}", type="primary", icon=ikon, width="stretch",
                    on_click=_hizli_karar, args=(k, yeni_durum),
                )  # fmt: skip
            st.button(
                "Kapat" if acik else "İncele", key=f"incele_{k.id}", width="stretch",
                icon=":material/expand_less:" if acik else ":material/edit:", on_click=_ac_kapat, args=(k,),
            )  # fmt: skip
        if acik:
            _ayrinti(k)

if len(kayitlar) > gosterilen:
    st.button(f"Daha fazla göster ({len(kayitlar) - gosterilen})", on_click=_daha_fazla, width="stretch")
