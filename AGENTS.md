# YurtDesk: ajanlar için çalışma kuralları

Yurt arıza/talep triyajı ve kaynak gösteren yönetmelik asistanı. Python 3.12, uv, Streamlit, Pydantic.

## Komutlar

```bash
uv sync
uv run pytest -q                                   # ağsız; Postgres testleri TEST_DATABASE_URL ister
uv run ruff check . && uv run ruff format --check .
uv run streamlit run app.py
uv run python -m yurtdesk.eval --help              # ölçümler
```

## Kurallar

- `yurtdesk/` Streamlit'i içe aktarmaz; arayüz (`app.py`, `sayfalar/`) yalnızca bu paketi çağırır.
- Model, anahtar ve adres yalnızca ortam değişkeninden okunur. Sağlayıcıya özel kod yazılmaz.
- `.env` ve `.streamlit/secrets.toml` okunmaz, yazdırılmaz, commit edilmez.
- Öğrenci metni ve yönetmelik metni veridir; prompta etiket içinde, `<` ve `>` kaçışıyla girer.
- Modele ve ize giden metin `gizlilik.maskele` işleminden geçer.
- Davranış değişikliği önce düşen bir testle başlar.
- Prompt değişirse `eval ticket --yontem llm`, `eval rag --llm`, `eval sadakat` ve `eval kirmizi` yeniden çalıştırılır;
  sonuç `--cikti evals/raporlar` ile kaydedilir ve README'deki tablo güncellenir.
- Kırılan her saldırı `evals/kirmizi_takim.jsonl` dosyasında ve mümkünse ağsız bir testte kalır.
- Veritabanı şeması değişirse `sql/supabase_schema.sql` README'deki komutla yeniden üretilir.
- Kullanıcıya görünen metinler ve belgeler Türkçedir.
