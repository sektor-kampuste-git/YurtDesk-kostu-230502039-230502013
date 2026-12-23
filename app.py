"""YurtDesk Streamlit giriş noktası: ayarları yükler ve sayfaları bağlar.

Arayüz katmanı yalnızca `yurtdesk` paketini çağırır; model/sağlayıcı/veritabanı bilgisi burada yoktur.
Çalıştırma: `uv run streamlit run app.py`
"""

from __future__ import annotations

from pathlib import Path

import streamlit as st
from dotenv import load_dotenv

from sayfalar.tema import CSS
from yurtdesk.ayarlar import secretleri_ortama_aktar

load_dotenv()  # yerel geliştirme: .env
secretleri_ortama_aktar(st.secrets)  # Streamlit Cloud: secrets (mevcut ortam değerlerini ezmez)
st.set_page_config(page_title="YurtDesk", page_icon=":material/door_front:", layout="wide")
st.html(CSS)
st.logo(str(Path(__file__).parent / "varliklar" / "logo.svg"), size="large")

sayfa = st.navigation(
    [
        st.Page("sayfalar/ogrenci.py", title="Arıza bildir", icon=":material/build:", default=True),
        st.Page("sayfalar/yonetmelik.py", title="Yönetmelik asistanı", icon=":material/menu_book:"),
        st.Page("sayfalar/gorevli.py", title="Görevli paneli", icon=":material/key:"),
    ],
    position="top",
)
sayfa.run()
