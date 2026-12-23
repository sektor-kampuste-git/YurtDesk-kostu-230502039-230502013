# YurtDesk — Adım 2-6 tasarımı (2026-11-27)

Kullanıcı tam yetki verdi ("her şey sende, proje bitene kadar durma"). Aşağıdaki kararların tamamı
yapımcının kararıdır; kullanıcı onayından geçmemiştir ve itiraz edilirse değiştirilebilir.

## Amaç
Öğrenci serbest metinle arıza bildirir → LLM tipli ticket önerir → öğrenci onaylar → **görevli** onaylar/düzeltir/çözer.
İkinci modül: yurt yönetmeliği üzerinde madde numarasıyla kaynak gösteren soru-cevap.

## Hedefler
- Talepler kalıcı saklanır (yerelde sıfır kurulum, bulutta Supabase).
- Görevli, modelin önerisini düzeltebilir; **orijinal model çıktısı ayrıca saklanır** → düzeltmeler eval verisine dönüşür.
- Eval, ağsız (kural tabanlı taban çizgisi) ve ağlı (gerçek LLM) çalışabilir; acil talep duyarlılığı (recall) ayrı raporlanır.
- RAG cevapları yalnızca getirilen maddelere dayanır, uydurulan madde numarası tespit edilir.
- Streamlit Community Cloud'a ve Docker'a hazır.

## Hedef olmayanlar
- Öğrenci kimlik doğrulaması / çoklu yurt (multi-tenant).
- Vektör veritabanı; yönetmelik birkaç düzine madde — BM25 yeterli ve bağımlılıksız.

## Anti-hedefler
- Öğrencinin "acil" yazmasıyla önceliğin yükselmesi.
- Modelin yönetmelikte olmayan bir kuralı kaynak gösteriyormuş gibi yazması.
- Anahtar/şifrenin koda veya depoya girmesi.

## Yaklaşımlar
**Depolama**
1. *supabase-py (REST)* — Supabase'e özgü, yerelde test edilemez.
2. *SQLite + Postgres (DATABASE_URL)* — **seçildi.** Supabase zaten Postgres; bağlantı dizesiyle çalışır,
   aynı SQL yerel geçici Postgres sunucusunda test edilebilir; SQLite sıfır kurulum.
3. *SQLAlchemy ORM* — iki tablo için fazla katman.

**Arama (RAG)**
1. *Embedding + vektör DB* — sağlayıcı anahtarı ve ek bağımlılık ister.
2. *BM25 + Türkçe kök kırpma (ilk 5 harf)* — **seçildi.** Ağsız, deterministik, ölçülebilir; madde sayısı az.

**Çevrimdışı mod** — LLM ayarı yoksa uygulama kural tabanlı çıkarıcıyla çalışır (demo + eval taban çizgisi);
RAG LLM'siz modda ilgili maddeleri doğrudan gösterir.

## Yapı
- `yurtdesk/depo.py` — `TalepDeposu`: `SqliteDeposu`, `PostgresDeposu`; `depo_olustur()` ortamdan seçer.
- `yurtdesk/kural.py` — anahtar kelime tabanlı çıkarıcı (taban çizgisi/çevrimdışı).
- `yurtdesk/rag.py` — madde parçalama, BM25, cevap üretimi, atıf doğrulama.
- `yurtdesk/eval.py` — `python -m yurtdesk.eval` ticket + RAG ölçümü, `evals/` veri setleri.
- `yurtdesk/ayarlar.py` — Streamlit secrets → ortam değişkeni köprüsü.
- `app.py` + `sayfalar/` — öğrenci, yönetmelik asistanı, görevli paneli (şifreli).
- `belgeler/ornek_yonetmelik.md` — açıkça "örnek" etiketli, bu proje için yazılmış yönetmelik.
- `sql/supabase_schema.sql`, `Dockerfile`, `requirements.txt`, `.streamlit/`.

## Görevli paneli
Şifre `GOREVLI_SIFRESI` (secrets/env); yoksa panel kilitli kalır. Filtre (durum/öncelik/kategori), acil olanlar üstte,
düzenle+onayla / reddet / çözüldü; özet metrikler (bekleyen, acil, ortalama maliyet).

## Yapımcıya kalanlar
Gerçek yönetmelik metninin `belgeler/` klasörüne konması, Supabase projesi ve deploy hesabı (kullanıcı eylemi).

## Arayüz yenilemesi (2026-12-23)
Kullanıcı "güzel, modern ve kullanışlı bir arayüz" istedi; aşağıdaki seçimler yapımcının kararıdır.
- **Görsel dil:** konum, emaye kapı plakası olarak çizilir (kobalt zemin, beyaz yazı); yazı tipi tabela kökenli Barlow.
  Dikkat çeken tek öğe plakadır; kırmızı yalnızca acil/hata içindir. Açık ve koyu tema.
- **Görevli paneli:** tablo + satır seçimi yerine kuyruk. En sık iş (öneriyi olduğu gibi onaylamak) tek tık; düzeltme
  formu kartın içinde açılır, telefonda da çalışır. Elenen: dialog (bağlamı örter), yan panel (telefonda listenin altına düşer).
- **Çakışma:** görevli kararı, kayıt ekrana geldiğinden beri değiştiyse yazılmaz (`guncelleme` değeri UPDATE koşuludur).
- **Güvenlik:** özel HTML yalnızca `sayfalar/tema.py` içinde üretilir; öğrenci ve model metni `escape` edilir.
