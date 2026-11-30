"""Öğrenci ekranı: serbest metin -> önizleme -> onay -> kalıcı kayıt; oturumdaki taleplerin durumu."""

from __future__ import annotations

import streamlit as st

from sayfalar.ortak import DURUM_ROZET, ONCELIK_ROZET, cikar, depo, hiz_izni, konum_metni, llm, mod_bilgisi
from yurtdesk.extract import CikarimHatasi, GirdiHatasi

ORNEKLER = [
    "B blok 3. kat banyoda musluk sabahtan beri akıyor",
    "312 numaralı odada prizden kıvılcım çıktı, yanık kokusu var!!",
    "wifi yine yok ya, A blokta kimse bağlanamıyor",
]

st.session_state.setdefault("onizleme", None)  # (metin, CikarimSonucu)
st.session_state.setdefault("gonderilen_idler", [])

st.markdown("### YurtDesk · Arıza ve talep bildirimi")
siniflandiran = "bir yapay zeka modeli tarafından" if llm() is not None else "anahtar kelime kurallarıyla otomatik"
st.caption(
    f"Yazdığınız mesaj {siniflandiran} sınıflandırılır; kayıt yurt görevlisi onayından sonra işleme alınır. "
    "Can güvenliğini tehdit eden durumlarda (yangın, gaz kokusu, su baskını) ayrıca nöbetçi görevliyi hemen arayın."
)
mod_bilgisi()

sol, sag = st.columns([3, 2], gap="large")

with sol:
    secili = st.selectbox("Örnek mesaj (isteğe bağlı)", ["—", *ORNEKLER])
    metin = st.text_area(
        "Sorunu kendi cümlelerinizle anlatın",
        value="" if secili == "—" else secili,
        height=140,
        max_chars=1000,
        placeholder="Örn. C blok 2. kat koridor lambası yanıp sönüyor",
    )
    if st.button("Analiz et", type="primary") and hiz_izni("analiz_zamanlari"):
        try:
            with st.spinner("Talep sınıflandırılıyor…"):
                st.session_state.onizleme = (metin.strip(), cikar(metin))
        except GirdiHatasi as e:
            st.warning(str(e))
        except CikarimHatasi:
            st.error("Talebiniz otomatik sınıflandırılamadı. Lütfen biraz daha ayrıntı yazıp tekrar deneyin.")
        except RuntimeError as e:  # eksik ortam değişkeni
            st.error(str(e))
        except Exception as e:  # noqa: BLE001 — ağ / sağlayıcı hatası; ayrıntıyı kullanıcıya göstermeyiz
            st.error(f"Model servisine ulaşılamadı ({type(e).__name__}). Lütfen biraz sonra tekrar deneyin.")

with sag:
    if st.session_state.onizleme is None:
        st.info("Analiz ettiğinizde, talebin nasıl kaydedileceği burada görünür.")
    else:
        gonderilecek_metin, sonuc = st.session_state.onizleme
        t = sonuc.ticket
        with st.container(border=True):
            st.markdown("**Şu şekilde kaydedilecek:**")
            st.markdown(f"**Kategori:** :blue-badge[{t.kategori.value}]  \n**Öncelik:** {ONCELIK_ROZET[t.oncelik]}")
            st.write(f"**Konum:** {konum_metni(t.konum)}")
            st.write(f"**Özet:** {t.ozet}")
            if t.gerekce:
                st.caption(f"Gerekçe: {t.gerekce}")
            if st.button("Doğru, gönder", type="primary", width="stretch"):
                try:
                    talep_id = depo().ekle(gonderilecek_metin, sonuc)
                except Exception as e:  # noqa: BLE001
                    st.error(f"Talep kaydedilemedi ({type(e).__name__}). Lütfen nöbetçi görevliye bildirin.")
                else:
                    st.session_state.gonderilen_idler.append(talep_id)
                    st.session_state.onizleme = None
                    st.toast(f"Talebiniz #{talep_id} numarasıyla görevliye iletildi.", icon="✅")
                    st.rerun()
            if st.button("Vazgeç / yeniden yaz", width="stretch"):
                st.session_state.onizleme = None
                st.rerun()
            st.caption("Bir alan yanlışsa mesajınızı daha açık yazıp yeniden analiz edin; görevli de düzeltebilir.")
        st.caption(
            f"Model: {sonuc.model} · {sonuc.girdi_token}+{sonuc.cikti_token} token · "
            f"${sonuc.maliyet_usd:.6f} · {sonuc.sure_sn:.1f} sn · deneme {sonuc.deneme_sayisi}"
        )

if st.session_state.gonderilen_idler:
    st.divider()
    st.markdown("**Bu oturumda gönderdiğiniz talepler**")
    satirlar = []
    for talep_id in reversed(st.session_state.gonderilen_idler):
        kayit = depo().getir(talep_id)
        if kayit is None:
            continue
        satirlar.append(
            {
                "No": f"#{kayit.id}",
                "Kategori": kayit.ticket.kategori.value,
                "Öncelik": ONCELIK_ROZET[kayit.ticket.oncelik],
                "Durum": DURUM_ROZET[kayit.durum],
                "Görevli notu": kayit.gorevli_notu or "",
                "Özet": kayit.ticket.ozet,
            }
        )
    st.dataframe(satirlar, width="stretch", hide_index=True)
    if st.button("Durumları yenile"):
        st.rerun()
