"""YurtDesk Streamlit arayüzü — şimdilik yalnızca öğrenci ekranı.

Arayüz katmanı yalnızca `yurtdesk` paketini çağırır; model/sağlayıcı bilgisi burada yoktur.
"""

from __future__ import annotations

import streamlit as st

from yurtdesk.extract import CikarimHatasi, GirdiHatasi, ticket_cikar
from yurtdesk.llm import LLMAyarlari, istemci_olustur
from yurtdesk.schema import Oncelik

st.set_page_config(page_title="YurtDesk", page_icon="🛠️", layout="wide")

ONCELIK_ROZET = {Oncelik.ACIL: "🔴 acil", Oncelik.NORMAL: "🟠 normal", Oncelik.DUSUK: "🟢 düşük"}
ORNEKLER = [
    "B blok 3. kat banyoda musluk sabahtan beri akıyor",
    "312 numaralı odada prizden kıvılcım çıktı, yanık kokusu var!!",
    "wifi yine yok ya, A blokta kimse bağlanamıyor",
]


@st.cache_resource
def _baglanti():
    ayarlar = LLMAyarlari.ortamdan()
    return ayarlar, istemci_olustur(ayarlar)


st.session_state.setdefault("talepler", [])
st.session_state.setdefault("onizleme", None)

st.markdown("### YurtDesk · Arıza ve talep bildirimi")
st.caption("Yazdığınız mesaj bir yapay zeka modeli tarafından sınıflandırılır; kayıt yurt görevlisi onayından sonra işleme alınır.")

sol, sag = st.columns([3, 2], gap="large")

with sol:
    secili = st.selectbox("Örnek mesaj (isteğe bağlı)", ["—"] + ORNEKLER)
    metin = st.text_area(
        "Sorunu kendi cümlelerinizle anlatın",
        value="" if secili == "—" else secili,
        height=140,
        max_chars=1000,
        placeholder="Örn. C blok 2. kat koridor lambası yanıp sönüyor",
    )
    if st.button("Analiz et", type="primary"):
        try:
            ayarlar, istemci = _baglanti()
            with st.spinner("Talep sınıflandırılıyor…"):
                st.session_state.onizleme = ticket_cikar(metin, istemci, ayarlar)
        except GirdiHatasi as e:
            st.warning(str(e))
        except CikarimHatasi:
            st.error("Talebiniz otomatik sınıflandırılamadı. Lütfen biraz daha ayrıntı yazıp tekrar deneyin.")
        except RuntimeError as e:  # eksik ortam değişkeni
            st.error(str(e))
        except Exception as e:  # ağ / sağlayıcı hatası
            st.error(f"Model servisine ulaşılamadı: {type(e).__name__}")

with sag:
    sonuc = st.session_state.onizleme
    if sonuc is None:
        st.info("Analiz ettiğinizde, talebin nasıl kaydedileceği burada görünür.")
    else:
        t = sonuc.ticket
        with st.container(border=True):
            st.markdown("**Şu şekilde kaydedilecek:**")
            a, b = st.columns(2)
            a.metric("Kategori", t.kategori.value)
            b.metric("Öncelik", ONCELIK_ROZET[t.oncelik])
            k = t.konum
            st.write(f"**Konum:** blok {k.blok or '—'} · kat {k.kat if k.kat is not None else '—'} · oda {k.oda or '—'}")
            st.write(f"**Özet:** {t.ozet}")
            if t.gerekce:
                st.caption(f"Gerekçe: {t.gerekce}")
            if st.button("Doğru, gönder"):
                st.session_state.talepler.append(t.model_dump(mode="json"))
                st.session_state.onizleme = None
                st.success("Talebiniz görevli onayına gönderildi.")
                st.rerun()
        st.caption(
            f"Model: {sonuc.model} · {sonuc.girdi_token}+{sonuc.cikti_token} token · "
            f"${sonuc.maliyet_usd:.6f} · {sonuc.sure_sn:.1f} sn · deneme {sonuc.deneme_sayisi}"
        )

if st.session_state.talepler:
    st.divider()
    st.markdown(f"**Bu oturumda gönderilen talepler ({len(st.session_state.talepler)})** — veritabanı bağlantısı sonraki adımda.")
    st.dataframe(st.session_state.talepler, use_container_width=True)
