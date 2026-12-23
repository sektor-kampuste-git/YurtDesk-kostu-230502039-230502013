"""Öğrenci ekranı: serbest metin -> önizleme -> onay -> kalıcı kayıt; oturumdaki taleplerin durumu."""

from __future__ import annotations

from datetime import UTC, datetime

import streamlit as st

from sayfalar.ortak import cikar, depo, hiz_izni, llm, mod_bilgisi
from sayfalar.tema import adimlar_html, gecen_sure, talep_html
from yurtdesk.extract import CikarimHatasi, GirdiHatasi

ORNEKLER = {
    "Akan musluk": "B blok 3. kat banyoda musluk sabahtan beri akıyor",
    "Kıvılcım çıkan priz": "312 numaralı odada prizden kıvılcım çıktı, yanık kokusu var!!",
    "Çalışmayan wifi": "wifi yine yok ya, A blokta kimse bağlanamıyor",
}
GIZLILIK_NOTU = (
    "Mesajınızı yurt görevlisi görür. İsim yazmayın; telefon, TC kimlik no, e-posta ve IBAN "
    "yapay zeka hizmetine gönderilmeden önce gizlenir."
)


def _ornegi_yaz() -> None:
    if secilen := st.session_state.ornek_secimi:
        st.session_state.talep_metni = ORNEKLER[secilen]


st.session_state.setdefault("onizleme", None)  # (metin, CikarimSonucu)
st.session_state.setdefault("gonderilen_idler", [])
if st.session_state.pop("formu_temizle", False):  # widget çizilmeden önce yapılmalı
    st.session_state.talep_metni = ""
    st.session_state.ornek_secimi = None

st.title("Arıza bildir")
st.markdown("Neyin, nerede bozulduğunu yazın. Görevli onaylayınca işleme alınır.")
st.warning("Yangın, gaz kokusu veya su baskını varsa önce nöbetçi görevliyi arayın.", icon=":material/emergency_home:")

sol, sag = st.columns([1, 1], gap="large")

with sol:
    metin = st.text_area(
        "Sorunu kendi cümlelerinizle anlatın",
        key="talep_metni",
        height=150,
        max_chars=1000,
        placeholder="C blok 2. kat koridor lambası yanıp sönüyor",
    )
    st.pills("Örnekle deneyin", list(ORNEKLER), key="ornek_secimi", on_change=_ornegi_yaz, wrap=True)
    if st.button("Önizle", type="primary", icon=":material/visibility:") and hiz_izni("analiz_zamanlari"):
        try:
            with st.spinner("Talep hazırlanıyor…"):
                st.session_state.onizleme = (metin.strip(), cikar(metin))
        except GirdiHatasi as e:
            st.warning(str(e))
        except CikarimHatasi:
            st.error("Talebiniz otomatik sınıflandırılamadı. Lütfen biraz daha ayrıntı yazıp tekrar deneyin.")
        except RuntimeError as e:  # eksik ortam değişkeni
            st.error(str(e))
        except Exception as e:  # noqa: BLE001 — ağ / sağlayıcı hatası; ayrıntıyı kullanıcıya göstermeyiz
            st.error(f"Model servisine ulaşılamadı ({type(e).__name__}). Lütfen biraz sonra tekrar deneyin.")
    siniflandiran = "bir yapay zeka modeli" if llm() is not None else "anahtar kelime kurallarıyla sistem"
    st.caption(f"Kategori, öncelik ve konumu {siniflandiran} çıkarır; görevli gerekirse düzeltir.")
    st.caption(GIZLILIK_NOTU)
    mod_bilgisi()

with sag:
    st.markdown("**Görevliye gidecek talep**")
    with st.container(border=True, key="kart_onizleme"):
        if st.session_state.onizleme is None:
            st.markdown("Mesajınızı yazıp **Önizle**'ye basın. Talebin görevliye nasıl gideceğini burada görürsünüz.")
        else:
            gonderilecek_metin, sonuc = st.session_state.onizleme
            eski = metin.strip() != gonderilecek_metin
            st.html(talep_html(sonuc.ticket))
            if sonuc.ticket.gerekce:
                st.text(f"Öncelik gerekçesi: {sonuc.ticket.gerekce}")
            if eski:
                st.info("Mesajı değiştirdiniz. Göndermek için yeniden önizleyin.")
            if st.button(
                "Görevliye gönder", type="primary", icon=":material/send:", width="stretch", disabled=eski
            ):  # fmt: skip
                try:
                    talep_id = depo().ekle(gonderilecek_metin, sonuc)
                except Exception as e:  # noqa: BLE001
                    st.error(f"Talep kaydedilemedi ({type(e).__name__}). Lütfen nöbetçi görevliye bildirin.")
                else:
                    st.session_state.gonderilen_idler.append(talep_id)
                    st.session_state.onizleme = None
                    st.session_state.formu_temizle = True
                    st.toast(f"{talep_id} numaralı talebiniz görevliye gönderildi.", icon=":material/check_circle:")
                    st.rerun()
            st.caption("Bir bilgi yanlışsa mesajınızı daha açık yazıp yeniden önizleyin.")
    if st.session_state.onizleme is not None:
        s = st.session_state.onizleme[1]
        st.caption(f"{s.model}, {s.girdi_token + s.cikti_token} token, \\${s.maliyet_usd:.6f}, {s.sure_sn:.1f} sn")

if st.session_state.gonderilen_idler:
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center"):
        st.subheader("Gönderdiğiniz talepler", width="content")
        if st.button("Durumları yenile", icon=":material/refresh:"):
            st.rerun()
    simdi = datetime.now(UTC)
    for talep_id in reversed(st.session_state.gonderilen_idler):
        kayit = depo().getir(talep_id)
        if kayit is None:
            continue
        with st.container(border=True, key=f"kart_{talep_id}"):
            zaman = gecen_sure(kayit.olusturma, simdi)
            st.html(talep_html(kayit.ticket, zaman, no=kayit.id, ek=adimlar_html(kayit.durum)))
            if kayit.gorevli_notu:
                st.text(f"Görevli notu: {kayit.gorevli_notu}")
    st.caption("Bu liste yalnızca bu oturumda görünür; sekmeyi kapatırsanız talep numaranızı not alın.")
