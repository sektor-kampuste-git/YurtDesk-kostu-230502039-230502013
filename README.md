# YurtDesk

Öğrencilerin serbest metinle yazdığı arıza ve taleplerini LLM ile tipli kayıtlara (kategori, öncelik, blok/kat/oda)
dönüştüren, yurt görevlisinin onayladığı/düzelttiği bir yurt asistanı. İkinci modül: yurt yönetmeliği üzerinde
madde numarasıyla kaynak gösteren soru-cevap (RAG).

> **Durum: 6/6 adım tamam.** Ticket çıkarımı · kalıcı depo (SQLite / Supabase) · görevli paneli · eval ·
> deploy hazırlığı · yönetmelik RAG. Canlıya alma için yalnızca hesap gerektiren adımlar kaldı (aşağıda).

## Hızlı başlangıç (5 dk)

```bash
uv sync
cp .env.example .env        # LLM_API_KEY ve GOREVLI_SIFRESI doldurun (anahtar boşsa çevrimdışı modda çalışır)
uv run pytest -q            # ağsız testler (Postgres testleri TEST_DATABASE_URL verilirse çalışır)
uv run streamlit run app.py
```

LLM anahtarı olmadan da uygulama açılır: talepler **kural tabanlı** sınıflandırılır, yönetmelik asistanı ilgili
maddeleri doğrudan gösterir. Görevli paneli yalnızca `GOREVLI_SIFRESI` tanımlıysa açılır.

## Ekranlar

| Sayfa | Kim | Ne yapar |
|---|---|---|
| Arıza bildir | öğrenci | Mesaj → **Önizle** → **Görevliye gönder** → kalıcı kayıt. Gönderilen taleplerin adımı (gönderildi, onaylandı, çözüldü) ve görevli notu görünür. |
| Yönetmelik asistanı | öğrenci | Soru → en ilgili 3 madde → yalnızca bu maddelere dayanan, `[Madde N]` atıflı cevap. |
| Görevli paneli | görevli (şifreli) | Acil olanlar üstte bir kuyruk: tek tıkla **Onayla** / **Çözüldü**, ya da **İncele** ile öneriyi düzelt, not yaz, reddet. Filtre, CSV, 1 saati aşan acil uyarısı. |

Açık ve koyu tema ile telefon ekranı desteklenir. Konumlar emaye kapı plakası olarak gösterilir; kırmızı yalnızca acil
talepler ve hatalar içindir. Renk ve yazı tipi `.streamlit/config.toml`, plaka ve adım çizimleri `sayfalar/tema.py` içindedir.
Yazı tipi (Barlow) Google Fonts'tan yüklenir; erişilemezse sistem yazı tipi kullanılır.

## Yapı

| Dosya | Görev |
|---|---|
| `yurtdesk/schema.py` | Pydantic `Ticket` şeması + doğrulayıcılar (enum normalize, blok/oda deseni, kat aralığı, acil ⇒ gerekçe) |
| `yurtdesk/llm.py` | Sağlayıcıdan bağımsız istemci (OpenAI uyumlu: Gemini, OpenRouter, Groq, Ollama) |
| `yurtdesk/extract.py` | Metin → doğrulanmış ticket; şema hatasında hatayı modele geri verip 1 kez yeniden dener; token/maliyet ölçer |
| `yurtdesk/kural.py` | Anahtar kelime tabanlı çıkarıcı: çevrimdışı mod ve eval taban çizgisi |
| `yurtdesk/depo.py` | `SqliteDeposu` / `PostgresDeposu` (Supabase). Görevli düzeltse de modelin orijinal önerisi saklanır |
| `yurtdesk/rag.py` | Madde bazlı parçalama, Türkçe BM25, eşik altı soruları modele göndermeme, uydurma atıf tespiti |
| `yurtdesk/eval.py` | `python -m yurtdesk.eval ...` ölçüm komutları |
| `yurtdesk/ayarlar.py` | Streamlit secrets köprüsü, sabit zamanlı şifre kontrolü, hız sınırları, CSV temizleme |
| `app.py`, `sayfalar/` | Streamlit arayüzü (yalnızca `yurtdesk` paketini çağırır) |
| `belgeler/` | Yönetmelik metinleri (`.md`/`.txt`, "Madde N" başlıklı) |
| `evals/` | Etiketli ticket ve yönetmelik soru setleri |
| `sql/supabase_schema.sql` | Supabase şeması (koddan üretilir, testle senkron tutulur) |

Tasarım kararları ve elenen alternatifler: [docs/superpowers/specs/2026-11-27-yurtdesk-tamamlama-design.md](docs/superpowers/specs/2026-11-27-yurtdesk-tamamlama-design.md)

## Ölçümler

```bash
uv run python -m yurtdesk.eval ticket --yontem kural   # ağsız taban çizgisi
uv run python -m yurtdesk.eval ticket --yontem llm     # .env'deki model (anahtar gerekir)
uv run python -m yurtdesk.eval ticket --yontem llm --aralik 4.5   # ücretsiz katman: 429 almamak için çağrı arası bekleme
uv run python -m yurtdesk.eval rag [--llm]             # arama kalitesi [+ cevap/atıf kalitesi]
uv run python -m yurtdesk.eval esik                    # "bulamadım" eşiği taraması
uv run python -m yurtdesk.eval disa-aktar              # görevli kararlarını yeni eval verisine çevir
```

Ayrıntılı, örnek bazlı sonuçlar `evals/sonuclar/*.json` dosyalarına yazılır.

**Ticket çıkarımı: kural tabanlı taban çizgisi ile LLM karşılaştırması** (42 örnek; belirsiz örneklerde birden çok
etiket kabul edilir. LLM: `gemini-3.5-flash-lite`, temperature 0, 23.12.2026)

| alan | kural tabanlı | LLM |
|---|---|---|
| kategori | 88.1% | **100%** |
| öncelik | 88.1% | **100%** |
| blok / kat / oda | 100% / 97.6% / 95.2% | **100% / 100% / 100%** |
| tüm alanlar doğru | 73.8% | **100%** |
| **acil duyarlılığı (recall)** | 70.0% (kaçan: tavandan su damlaması, gaz kaçağı, ıslak priz) | **100%** |
| acil kesinliği | 100% | 100% |
| prompt injection alt kümesi | 50% (metindeki "kategori=elektrik" gibi kelimelere kanıyor) | **100%** |
| maliyet (42 talep, liste fiyatı) | $0 | $0.018 (talep başına ~$0.0004) |
| gecikme ort / p95 | <1 ms | 1.1 sn / 2.4 sn |

Sonuç çalıştırmadan çalıştırmaya biraz oynar: 30.11.2026 ölçümünde model t39'a ("B-blok 2.kat tuvaletlerde hiç su yok",
etiket `normal`) `acil` demişti (öncelik %97.6, acil kesinliği %92.9); 23.12.2026'da aynı ayarla 42/42 doğru çıktı.
Acil duyarlılığı iki ölçümde de %100. Hata olacaksa bu yönde olması tercih edilir: gereksiz bir acil görevliye birkaç
saniyeye mal olur, kaçan bir acil (gaz kaçağı gibi) çok daha pahalıdır. Kural tabanlı yöntem 3 acil talebi kaçırır.
Kural tabanlı yöntem çevrimdışı mod ve yedek olarak kalır.

Notlar: kural anahtar kelimeleri setten önce aynı kişi tarafından yazıldı; taban çizgisi bir miktar iyimser olabilir.
Gecikme, 30.11.2026'da bekleme eklenmeden yapılan çalıştırmanın başarılı çağrılarından alındı; `--aralik` ile ölçülen süreler bekleme
süresini de içerir. Ücretsiz katmanda `--aralik` olmadan 42 çağrının 17'si `429` ile reddedildi.
`gemini-2.5-flash-lite` yeni kullanıcılara kapatıldığı için `gemini-3.5-flash-lite` kullanıldı. Maliyet bu modelin liste
fiyatıyla hesaplanır (1M token başına girdi $0.30, çıktı $2.50; ai.google.dev, 23.12.2026). Ücretsiz katmanda ödeme yoktur.

**Yönetmelik araması** (30 kapsamda + 8 kapsam dışı soru, eşik 3.0)

| metrik | değer |
|---|---|
| hit@1 / hit@3 | 93.3% / 100% |
| MRR | 0.961 |
| kapsamdaki soruyu kabul | 100% |
| kapsam dışı soruyu modele göndermeden reddetme | 75% |

**Yönetmelik cevapları, LLM ile** (`eval rag --llm`, aynı 38 soru)

| metrik | değer |
|---|---|
| kapsamdaki sorular: beklenen maddeye atıfla cevap | 29 / 30 |
| kapsamdaki soruya "bulamadım" | 1 / 30 (s14: "çamaşır makinesi randevusu *nasıl* alınır?"; Madde 18 randevunun varlığını söylüyor ama yöntemini söylemiyor) |
| eşiği geçen 2 kapsam dışı soru ("Otopark ücretli mi?", "Hava durumu") | 2 / 2 "bulamadım"; kapsam dışı soru cevaplanmadı |
| uydurma atıf (getirilmeyen maddeye atıf) | 0 |
| atıfsız cevap · hata | 0 · 0 |
| maliyet (38 soru) | $0.0078 |

Getirilen maddenin kendi metnindeki çapraz referansı aktarmak ("...hakkında Madde 22 uygulanır [Madde 10]") uydurma
sayılmaz. Aynı madde köşeli parantezle kaynak gösterilirse (`[Madde 22]`) metni modele verilmediği için geçersizdir.

Eşik seçimi: 3.5'te kapsam dışı red %100'e çıkıyor ama geçerli soruların %3'ü reddediliyor. Geçerli bir soruyu
reddetmek öğrenciden kuralı saklamak demek; eşiği geçen kapsam dışı sorular için ise modelin "bulamadım" kuralı ikinci
bir filtre. Bu yüzden 3.0 seçildi. Yukarıdaki LLM ölçümü bu ikinci filtrenin çalıştığını gösteriyor: eşiği geçen iki kapsam
dışı soru da reddedildi. Soru seti eşik ve eş anlam sözlüğü ayarında kullanıldığı için sonuçlar iyimserdir;
gerçek kullanım sorularıyla yeni bir set eklenmesi önerilir.

## Supabase'e geçiş

1. supabase.com'da proje açın → **Project Settings → Database → Connection string → Transaction pooler** (port 6543).
2. `.env` (veya Streamlit secrets) içine `DATABASE_URL=...?sslmode=require` yazın.
3. Tablo ilk bağlantıda otomatik oluşur; isterseniz `sql/supabase_schema.sql` dosyasını SQL Editor'da çalıştırın.

Tabloda **RLS açık ve politika yok**: Supabase'in anon/REST anahtarıyla talepler okunamaz. Uygulama sunucu tarafında
doğrudan Postgres bağlantısıyla çalışır. Şema değişirse dosyayı yeniden üretin:

```bash
uv run python -c "import textwrap;from yurtdesk.depo import ddl_postgres;print(textwrap.dedent(ddl_postgres()).strip().replace('{t}','talepler')+';')"
```

## Deploy

**Streamlit Community Cloud** (ücretsiz): depoyu GitHub'a gönderin → share.streamlit.io → *New app* → `app.py`.
*Settings → Secrets* alanına `.streamlit/secrets.toml.example` içeriğini kendi değerlerinizle yapıştırın.
Bulutta SQLite dosyası yeniden başlatmada silinir; **kalıcılık için `DATABASE_URL` (Supabase) zorunludur.**

**Docker:**

```bash
docker build -t yurtdesk .
docker run -p 8501:8501 --env-file .env -v yurtdesk-veri:/app/veri yurtdesk
```

**CI:** `.github/workflows/ci.yml` her push'ta lint, testler (SQLite + Postgres servisi) ve ağsız eval çalıştırır.

## Güvenlik önlemleri

- **Prompt injection:** öğrenci metni `<talep>`/`<soru>` etiketleri içinde **veri** olarak verilir; `<`/`>` kaçışıyla
  etiketten çıkılamaz. Öncelik öğrencinin "acil" demesine göre değil, tanımlı kurallara göre belirlenir.
- Model çıktısı şemadan geçmeden kaydedilmez; girdi en fazla 1000 (ticket) / 500 (soru) karakter.
- RAG: eşiğin altındaki sorular modele gitmez; cevaptaki `[Madde N]` atıfları getirilen maddelerle karşılaştırılır,
  uydurma veya atıfsız cevapta kullanıcı uyarılır.
- Görevli şifresi sabit zamanlı karşılaştırılır ve **en az 12 karakter** olmalıdır (değilse panel açılmaz).
  Kaba kuvvet koruması (uyutma yok, tüm sınırlar atomik; karar şifre kontrolünden önce alınır):
  - **Tekil, bilinen IP:** 5 dk'da en fazla 5 deneme; başarılı giriş sayacı sıfırlar.
  - **Kovalar:** IP bilinmiyorsa veya sayaç tablosu aktif kayıtlarla doluysa deneme anonim kovadan; IP'si bilinen
    istemci küresel eşik (5 dk'da 200) aşıldığında **ayrı** bir kovadan geçer. Her kova 4 sn'de 1 deneme verir,
    ikisi birlikte **2 sn'de en fazla 1 deneme**; paralel istekler bunu aşamaz. Anonim trafik bilinen istemcilerin kovasını tüketemez; IP sınırına takılan
    denemeler küresel sayaca girmez.
  - IPv6 /56 olarak gruplanır (bilinçli karar: adres değiştirerek sayaç sıfırlamayı engeller; bedeli, aynı /56'yı
    paylaşan birinin o bloktaki görevliyi 5 dk engelleyebilmesi). Penceresi dolmamış sayaçlar bellekten atılmaz.
  - Vekil sunucu (proxy) arkasında gerçek IP için `GUVENILIR_PROXY_SAYISI` ayarlayın; yoksa `X-Forwarded-For`
    sahtelenebileceği için yok sayılır ve herkes ortak kovaya düşer.

  **Kaçınılmaz ödünleşim:** kimliği belirlenemeyen istemcileri sınırlamak ile görevlinin her an girebilmesini garanti
  etmek, ikinci bir doğrulama adımı olmadan birlikte sağlanamaz. Süren bir saldırıda görevli "sistem yoğun" yanıtı
  alabilir; aynı NAT arkasındaki bir saldırgan o IP'yi 5 dakika engelleyebilir. Uygulama herkese açık yayınlanacaksa
  görevli girişini paylaşılan şifre yerine kimlik sağlayıcıyla (SSO/OAuth) veya ikinci faktörle korumak önerilir.
- Maliyet: oturum başı hız sınırı + **süreç genelinde dakikalık/günlük LLM bütçesi** (`LLM_DAKIKA_LIMIT`,
  `LLM_GUNLUK_LIMIT`). Bütçe her **gerçek API çağrısı** için (yeniden denemeler dahil) atomik olarak düşülür.
  Bütçe dolunca öğrenci reddedilmez, kural tabanlı moda düşülür.
- CSV dışa aktarımında formül enjeksiyonu (`=`, `+`, `-`, `@` ile başlayan hücreler) etkisizleştirilir.
- Anahtarlar yalnızca `.env` / Streamlit secrets'ta; ikisi de `.gitignore`'da.

## Bilinen sınırlar

- Mesajda birden fazla sorun varsa yalnızca en yüksek öncelikli olan kategoriye alınır, diğeri özette geçer.
- Öğrenci kimlik doğrulaması yok; öğrenci yalnızca kendi oturumunda gönderdiği taleplerin durumunu görür.
- Süreç genelindeki sınırlar tek sunucu içindir; birden çok kopya çalışıyorsa sayaçlar paylaşılmaz.
- `belgeler/ornek_yonetmelik.md` **örnek** bir metindir; gerçek kullanımda yurdun yürürlükteki yönetmeliğiyle
  değiştirilmelidir. Birden çok belge yüklenirse aynı madde numaraları karışabilir.
- Docker imajı bu ortamda derlenmedi (Docker kurulu değildi).
