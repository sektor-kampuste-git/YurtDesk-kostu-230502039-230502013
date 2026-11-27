-- YurtDesk Supabase şeması.
-- Supabase panelinde SQL Editor'a yapıştırıp çalıştırın (uygulama ilk bağlantıda da otomatik oluşturur).
-- Bu dosya yurtdesk/depo.py::ddl_postgres() fonksiyonundan üretilir; elle değiştirmeyin.

CREATE TABLE IF NOT EXISTS talepler (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    olusturma TIMESTAMPTZ NOT NULL DEFAULT now(),
    guncelleme TIMESTAMPTZ NOT NULL DEFAULT now(),
    metin TEXT NOT NULL CHECK (char_length(metin) <= 1000),
    kategori TEXT NOT NULL CHECK (kategori IN ('tesisat', 'elektrik', 'internet', 'temizlik', 'gürültü', 'diğer')),
    oncelik TEXT NOT NULL CHECK (oncelik IN ('düşük', 'normal', 'acil')),
    blok TEXT, kat INTEGER, oda TEXT,
    ozet TEXT NOT NULL,
    gerekce TEXT,
    model_ticket JSONB NOT NULL,
    durum TEXT NOT NULL CHECK (durum IN ('beklemede', 'onaylandı', 'reddedildi', 'çözüldü')),
    gorevli_notu TEXT,
    model TEXT NOT NULL,
    girdi_token INTEGER NOT NULL DEFAULT 0,
    cikti_token INTEGER NOT NULL DEFAULT 0,
    maliyet_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    sure_sn DOUBLE PRECISION NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS talepler_durum_idx ON talepler (durum);
-- Supabase: RLS açık ve politika yok => anon/authenticated REST anahtarıyla tabloya erişilemez.
-- Uygulama sunucu tarafında doğrudan Postgres bağlantısıyla (tablo sahibi rolü) çalışır.
ALTER TABLE talepler ENABLE ROW LEVEL SECURITY;
