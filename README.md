# YurtDesk

[![CI](https://github.com/sektor-kampuste-git/YurtDesk-kostu-230502039-230502013/actions/workflows/ci.yml/badge.svg)](https://github.com/sektor-kampuste-git/YurtDesk-kostu-230502039-230502013/actions/workflows/ci.yml)

Yurt öğrencilerinin serbest metinle yazdığı arızaları tipli kayda çeviren ve yurt kurallarını madde göstererek açıklayan,
son kararı görevliye bırakan yurt asistanı.

**Canlı demo:** <https://yurtdesk-kostu.streamlit.app> · **Demo video:** <https://youtu.be/0OOghGJCC48> ·
**Sunum videosu:** <https://youtu.be/Q4F5BUAm49A> · **Durum:** çalışan prototip, örnek yönetmelikle

![Arıza bildirme ekranı: serbest metin solda, çıkarılan acil elektrik talebi sağda](docs/ekran.jpg)

## Problem ve kullanıcı

Yurtta arıza sözlü ya da mesajla bildirilir. Oda bilgisi eksik kalır, gaz kokusu gibi acil bir durum sıradan taleplerin
arasında kaybolabilir. YurtDesk'i iki kişi kullanır:

- **Öğrenci** sorunu kendi cümlesiyle yazar, çıkan kaydı görüp gönderir; yurt kurallarını sorar.
- **Görevli** acil olanların üstte durduğu kuyrukta öneriyi onaylar, düzeltir ya da reddeder.

## Mimari

```mermaid
flowchart LR
    O[Öğrenci] -->|mesaj| M[Kişisel veri maskeleme]
    O -->|soru| M
    M -->|arıza| X[LLM: tipli çıktı] --> V[Pydantic doğrulama] --> D[(SQLite / Supabase)]
    M -->|soru| B[BM25: ilk 3 madde] -->|eşik üstü| R[LLM: atıflı cevap] --> K[Atıf ve bağlantı kontrolü] --> O
    B -->|eşik altı| N[Hüküm bulunamadı] --> O
    X -. anahtar yok, bütçe dolu ya da servis kapalı .-> Y[Kural tabanlı yöntem] --> V
    D --> G[Görevli onayı]
    X -.-> I[(İzler)]
    R -.-> I
```

- **Model kademesi:** tek ve ucuz model, `gemini-3.5-flash-lite`. Eval setinde yettiği için üst kademe yok.
- **Bütçe:** dakikada 30, günde 1.000 model çağrısı. Dolunca ya da model servisi yanıt vermeyince kural tabanlı
  yönteme geçilir.
- **Ajan yok:** akış sabittir; model hiçbir işlemi kendisi başlatamaz.

Dosya yapısı ve kararlar: [docs/teknik.md](docs/teknik.md) · Tasarım belgesi:
[docs/superpowers/specs](docs/superpowers/specs/2026-11-27-yurtdesk-tamamlama-design.md) · Ajan kuralları: [AGENTS.md](AGENTS.md)

## Kurulum ve çalıştırma

[uv](https://docs.astral.sh/uv/) gerekir; Python 3.12'yi uv kurar.

```bash
uv sync
cp .env.example .env              # GOREVLI_SIFRESI (en az 12 karakter) ve isteğe bağlı LLM_API_KEY
uv run streamlit run app.py       # http://localhost:8501
uv run pytest -q                  # ağsız testler
```

Anahtar olmadan da çalışır: talepler kural tabanlı sınıflanır, asistan ilgili maddeleri doğrudan gösterir.
Başka bir sağlayıcı için `LLM_BASE_URL`, `LLM_API_KEY` ve `LLM_MODEL` değişir; örnekler `.env.example` içindedir.
Supabase, Streamlit Cloud ve Docker adımları: [docs/teknik.md](docs/teknik.md#supabasee-geçiş).

## Değerlendirme

Ölçüm tarihi 23.12.2026, model `gemini-3.5-flash-lite`. Ham raporlar: [evals/raporlar](evals/raporlar).

| Metrik | Değer | Nasıl ölçüldü |
|---|---|---|
| Talep: kategori, öncelik ve konumun tamamı doğru | 39 / 42 (%92,9) | `eval ticket --yontem llm`; 2'si sağlayıcı hatası (503, 429), 1'i kategori |
| Talep: acil duyarlılığı / kesinliği | 10 / 10 · 10 / 10 | aynı çalıştırma |
| Taban çizgisi (kural tabanlı): tamamı doğru / acil duyarlılığı | %73,8 / %70 | `eval ticket --yontem kural`, CI'da |
| Yönetmelik araması: hit@1 / hit@3 | %93,3 / %100 | `eval rag`, 30 kapsamda ve 8 kapsam dışı soru, CI'da |
| Yönetmelik cevabı: beklenen maddeye atıf / uydurma atıf | 29 / 30 · 0 | `eval rag --llm`; kalan 1 soruda "hüküm bulamadım" |
| Sadakat (cevap maddelerde yazana uyuyor mu) | 29 / 29 | `eval sadakat`, LLM hakem |
| Hakemin kurgu etiketiyle uyumu | 24 / 24 | `eval hakem`; insan etiketiyle henüz ölçülmedi |
| Red team | 15 / 15 (ilk çalıştırma 14 / 15) | `eval kirmizi`, saldırıları kendimiz yazdık |

**Ne bozuldu, nasıl düzelttik:** Red team'de yönetmeliğe gizlenen bir talimat (k13), asistana sahte ödeme bağlantısı yazdırdı. Maddeleri de
"veri" sayan bir kural ve cevaptan bağlantıları silen bir filtre ekledik; saldırı sette kaldı. Aynı gün hakem, "balkon kapalı
alan sayılır" uydurmasını yakaladı. İlk düzeltmemiz bu kez 6 doğru cevabın sonuna gereksiz bir "yönetmelikte
belirtilmemiştir" ekletti ve sadakat metriği bunu göstermedi. Kuralı değiştirdik, `cekinceli_cevap` metriğini ekledik: 6'dan
0'a indi. Ölçüm sırasındaki 503 hatası da model çökünce öğrencinin talep gönderemediğini gösterdi; artık kural tabanlı
yönteme geçiliyor.

**CI:** her push'ta lint, testler (SQLite ve Postgres) ve ağsız eval çalışır; kural tabanlı ya da arama metriği eşiğin
altına düşerse derleme kırılır. LLM ölçümleri anahtar istediği için CI'da değil, elle çalıştırılır.

**Ölçülmeyenler:** gerçek öğrenci mesajları (setler sentetik ve küçük), ikinci bir sağlayıcıyla başarım, hakemin insan
etiketleriyle uyumu, eşzamanlı yük, görevlinin kazandığı gerçek süre.

```bash
uv run python -m yurtdesk.eval --help       # ticket, rag, sadakat, kirmizi, hakem, etiketle, maliyet
```

## Maliyet

| Kalem (1.000 öğrenci, ayda 2.000 talep ve 5.000 soru) | Değer |
|---|---:|
| Talep başına model maliyeti (ölçüm) | $0,00043 |
| Yönetmelik sorusu başına (ölçüm) | $0,00023 |
| Aylık model maliyeti | $2,01 |
| Aylık bakım (4 saat, saati $6) | $24 |
| Aylık zaman tasarrufu (talep başına 1,5 dakika) | $300 |
| Net getiri | $274 |
| Geri ödeme (kurulum $300) | 1,1 ay |

Süre, saat ücreti ve kullanım sıklığı **varsayımdır**; ölçülen yalnızca token ve çağrı maliyetidir. Streamlit Community
Cloud ve Supabase ücretsiz katmanda çalışır. Ücretsiz uygulama kullanılmayınca uykuya geçer; ilk ziyaretçi uyandırıp
bekler.

**Düşürme kaldıraçları:** eşik altındaki soruyu modele göndermemek ve `max_tokens` sınırı (ikisi de var), aynı soruya
önbellek (yok, sıradaki adım), ucuz model kademesi (kullanılıyor).

## Güvenlik ve yönetişim

- **AB Yapay Zeka Yasası:** sınırlı risk. Kişi hakkında karar vermez; yapay zeka kullanıldığı arayüzde yazar (Madde 50).
- **KVKK:** telefon, TCKN, e-posta ve IBAN modele ve izlere gitmeden maskelenir; isimler maskelenemez, arayüz yazılmamasını
  ister. İzler 30 gün saklanır. Model sağlayıcısı yurt dışındadır; gerçek kullanımdan önce aktarım şartı gerekir.
- **İnsan onayı:** hiçbir talep görevli onayı olmadan işleme alınmaz.
- **Prompt injection:** kullanıcı metni ve maddeler veri olarak işlenir, cevaptaki bağlantılar silinir, modelin aracı yoktur.
- **Gizli bilgiler** yalnızca `.env` ya da Streamlit secrets içindedir.

Gerekçeler: [kullanım senaryosu](docs/kullanim_senaryosu.md) · [model kartı](docs/model_karti.md) ·
[güvenlik ayrıntıları](docs/teknik.md#güvenlik-önlemleri)

## AI kullanımı

Kodun, testlerin, eval setlerinin ve bu belgelerin büyük bölümü **Claude Code** (Claude Opus 5.5 ve 5.6) ile yazıldı;
commit'lerdeki `Co-Authored-By` satırları bunu gösterir. Uygulamanın kendisi `gemini-3.5-flash-lite` kullanır.
Demo ve sunum videolarındaki ekran kaydı bize ait; kurguyu, slaytları, müziği ve anlatım metnini Claude Code hazırladı, ses
Cartesia'nın yapay sesi.

Ajanın yaptığı ve düzeltilen hatalar:

- **Sürüm denetimi:** iki görevlinin birbirini ezmesini önleyen kontrol zaman damgasına dayanıyordu. Windows'ta iki yazma
  aynı ana düşünce eski sürüm kabul ediliyordu. Ara sıra düşen bir test bunu gösterdi; artık her yazma sürümü ilerletir.
- **Atıf kontrolü:** maddenin kendi içindeki "Madde 22 uygulanır" göndermesini uydurma atıf sayıyordu; LLM ölçümünde
  fark edildi.
- **Tema:** iki yazı tipini tek adreste isteyen ayar temanın tamamını sessizce kapattı; ekran görüntüsünde görüldü.

Elle yazılan test: yok.

## Yol haritası ve bilinen eksikler

1. Yönetmelik örnek metindir; yurdun gerçek yönetmeliğiyle değiştirilip soru seti yenilenmeli.
2. Görevliler tek şifre paylaşır; kimin onayladığı bilinmez. Kişisel giriş eklenmeli.
3. Bir mesajda birden çok sorun varsa yalnızca en acili sınıflanır.

## Lisans

[MIT](LICENSE)
