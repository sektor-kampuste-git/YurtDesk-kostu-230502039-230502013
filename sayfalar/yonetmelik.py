"""Yönetmelik asistanı: madde numarasıyla kaynak gösteren soru-cevap."""

from __future__ import annotations

import streamlit as st
from openai import OpenAIError

from sayfalar.ortak import hiz_izni, llm, llm_butcesi_al, yonetmelik
from sayfalar.tema import cevap_html
from yurtdesk.iz import rag_izi
from yurtdesk.rag import RagCevap, cevapla

ORNEK_SORULAR = [
    "Ziyaretçiler saat kaça kadar kabul ediliyor?",
    "Odamda kettle kullanabilir miyim?",
    "Ayda kaç gece izin alabilirim?",
]

st.session_state.setdefault("rag_gecmisi", [])  # [(soru, RagCevap | str)]

st.title("Yönetmelik asistanı")
st.markdown(
    "Yurt kurallarını sorun; cevap, dayandığı maddeyle birlikte gelir. Bağlayıcı karar için yurt müdürlüğüne danışın."
)
indeks = yonetmelik()
kaynaklar = sorted({m.kaynak for m in indeks.maddeler})
if any("ornek" in k for k in kaynaklar):
    st.info("Şu an **örnek** yönetmelik yüklü (tanıtım amaçlı, resmi metin değildir).", icon=":material/info:")
if llm() is None:
    st.caption("Çevrimdışı mod: cevap üretilmez, ilgili maddeler doğrudan gösterilir.")
else:
    st.caption("Cevapları bir yapay zeka modeli yazar ve hata yapabilir. Sorunuza kişisel bilgi yazmayın.")


def _goster(c: RagCevap) -> None:
    st.html(cevap_html(c.cevap))
    if c.gecersiz_atiflar:
        st.warning(
            f"Cevap, getirilen maddeler arasında olmayan madde(ler)e atıf yapıyor: "
            f"{', '.join('Madde ' + a for a in c.gecersiz_atiflar)}. Lütfen aşağıdaki kaynakları esas alın."
        )
    elif c.atifsiz:
        st.warning("Cevap herhangi bir maddeye atıf yapmıyor; doğrulamak için aşağıdaki kaynaklara bakın.")
    for sira, b in enumerate(c.kaynaklar):
        acik = c.mod == "cikarimsal" and sira == 0
        with st.expander(b.madde.etiket, expanded=acik, icon=":material/article:"):
            if b.madde.bolum:
                st.caption(b.madde.bolum)
            st.write(b.madde.metin)
    if c.model:
        st.caption(f"{c.model}, {c.girdi_token + c.cikti_token} token, \\${c.maliyet_usd:.6f}, {c.sure_sn:.1f} sn")


ornek_soru = None
ornek_alani = st.empty()
if not st.session_state.rag_gecmisi:
    with ornek_alani.container():
        st.markdown("**Sık sorulanlar**")
        for ornek in ORNEK_SORULAR:
            if st.button(ornek, icon=":material/chat_bubble:"):
                ornek_soru = ornek

for gecmis_soru, gecmis_cevap in st.session_state.rag_gecmisi:
    with st.chat_message("user", avatar=":material/person:"):
        st.write(gecmis_soru)
    with st.chat_message("assistant", avatar=":material/menu_book:"):
        if isinstance(gecmis_cevap, RagCevap):
            _goster(gecmis_cevap)
        else:
            st.error(gecmis_cevap)

soru = st.chat_input("Yönetmelikle ilgili sorunuzu yazın") or ornek_soru
if soru and hiz_izni("rag_zamanlari", maks=8):
    ornek_alani.empty()
    with st.chat_message("user", avatar=":material/person:"):
        st.write(soru)
    with st.chat_message("assistant", avatar=":material/menu_book:"):
        baglanti = llm()
        ayarlar, istemci = baglanti if baglanti else (None, None)
        try:
            with st.spinner("Yönetmelik taranıyor…"):
                # Bütçe dolduysa cevap üretilmez, ilgili maddeler gösterilir.
                try:
                    c = cevapla(soru, indeks, istemci, ayarlar, butce=llm_butcesi_al)
                except OpenAIError as e:
                    rag_izi(soru, hata=e)
                    c = cevapla(soru, indeks)
        except ValueError as e:
            sonuc: RagCevap | str = str(e)
            st.warning(sonuc)
        except Exception as e:  # noqa: BLE001
            rag_izi(soru, hata=e)
            sonuc = f"Model servisine ulaşılamadı ({type(e).__name__}). Lütfen biraz sonra tekrar deneyin."
            st.error(sonuc)
        else:
            sonuc = c
            rag_izi(soru, c)
            _goster(c)
    st.session_state.rag_gecmisi.append((soru, sonuc))
