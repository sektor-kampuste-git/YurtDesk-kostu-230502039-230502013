"""YurtDesk Streamlit giriş noktası: ayarları yükler ve sayfaları bağlar.

Arayüz katmanı yalnızca `yurtdesk` paketini çağırır; model/sağlayıcı/veritabanı bilgisi burada yoktur.
Çalıştırma: `uv run streamlit run app.py`
"""

from __future__ import annotations

import streamlit as st
from dotenv import load_dotenv

from yurtdesk.ayarlar import secretleri_ortama_aktar

load_dotenv()  # yerel geliştirme: .env
secretleri_ortama_aktar(st.secrets)  # Streamlit Cloud: secrets (mevcut ortam değerlerini ezmez)
st.set_page_config(page_title="YurtDesk", page_icon="🛠️", layout="wide")

sayfa = st.navigation(
    {
        "Öğrenci": [
            st.Page("sayfalar/ogrenci.py", title="Arıza bildir", icon="🛠️", default=True),
            st.Page("sayfalar/yonetmelik.py", title="Yönetmelik asistanı", icon="📘"),
        ],
        "Yurt görevlisi": [st.Page("sayfalar/gorevli.py", title="Görevli paneli", icon="🧰")],
    }
)
sayfa.run()
