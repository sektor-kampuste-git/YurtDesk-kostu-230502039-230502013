# YurtDesk

Öğrencilerin serbest metinle yazdığı arıza ve taleplerini LLM ile tipli kayıtlara (kategori, öncelik, blok/kat/oda) dönüştüren, yurt görevlisinin onayladığı/düzelttiği bir yurt asistanı. İkinci modül: yurt yönetmeliği üzerinde kaynak gösteren RAG soru-cevap.

> Durum: **Adım 1/6** — ticket çıkarımı (lokal) + öğrenci ekranı. Supabase, görevli paneli, eval, deploy ve RAG sonraki adımlar.

## Kurulum (5 dk)

```bash
uv sync
cp .env.example .env   # LLM_BASE_URL / LLM_API_KEY / LLM_MODEL doldurun
uv run pytest -q       # ağsız testler
uv run streamlit run app.py
```

## Yapı

| Dosya | Görev |
|---|---|
| `yurtdesk/schema.py` | Pydantic `Ticket` şeması + doğrulayıcılar (enum normalize, blok/oda deseni, kat aralığı, acil ⇒ gerekçe zorunlu) |
| `yurtdesk/llm.py` | Sağlayıcıdan bağımsız istemci; tüm ayarlar ortam değişkenlerinden |
| `yurtdesk/extract.py` | Metin → doğrulanmış ticket; şema hatasında modele hatayı geri verip 1 kez yeniden dener; token/maliyet ölçer |
| `app.py` | Streamlit arayüzü (yalnızca `yurtdesk` paketini çağırır) |
| `tests/` | Sahte istemciyle ağsız testler |

## Injection savunmaları (ilk sürüm)
- Öğrenci metni `<talep>` etiketleri içinde **veri** olarak verilir; sistem promptu içindeki talimatların yok sayılmasını söyler.
- Kullanıcının kendi `</talep>` etiketini yazarak veriden çıkması `<`/`>` kaçışıyla engellenir.
- Öncelik öğrencinin "acil" demesine değil, tanımlı kurallara göre belirlenir.
- Model çıktısı şemadan geçmeden kaydedilmez; 1000 karakter girdi sınırı.

## Bilinen sınırlar
- Mesajda birden fazla sorun varsa yalnızca en yüksek öncelikli olan kategoriye alınır, diğeri özette geçer.
