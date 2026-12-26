# YurtDesk

## 1. Takım

| Ad Soyad | Üniversite / No | GitHub | Sorumluluk |
|---|---|---|---|
| Doğaner Akkül | KOSTÜ / 230502039 | [@doganerakkul](https://github.com/doganerakkul) | Fikir ve kapsam (ortak), test etme, demo video, sunum (ortak) |
| Muhammed Bahadır Kulaksız | KOSTÜ / 230502013 | [@BahadirKL](https://github.com/BahadirKL) | Fikir ve kapsam (ortak), arayüz kararları, sunum (ortak) |

Projeyi tek bilgisayarda birlikte yaptık, bu yüzden commit'ler Doğaner'in adıyla görünüyor. 24.12.2026'dan itibaren ortak
çalıştığımız commit'lerde Bahadır'ı `Co-authored-by` satırıyla belirtiyoruz.

## 2. Proje

- **Ad:** YurtDesk, yapay zeka destekli yurt asistanı
- **Tek cümle:** Yurt öğrencilerinin serbest metinle yazdığı arızaları tipli kayda çeviren, yurt kurallarını madde
  göstererek açıklayan ve son kararı görevliye bırakan bir yapay zeka uygulaması.
- **Canlı demo:** <https://yurtdesk-kostu.streamlit.app>
- **Demo video:** <https://youtu.be/0OOghGJCC48> (1:30)
- **Sunum videosu:** <https://youtu.be/Q4F5BUAm49A> (2:56)
- **Repo:** <https://github.com/sektor-kampuste-git/YurtDesk-kostu-230502039-230502013>
- **Kullanım senaryosu özeti:** [docs/kullanim_senaryosu.md](docs/kullanim_senaryosu.md)
- **Model kartı:** [docs/model_karti.md](docs/model_karti.md)

Öğrenci sorunu kendi cümlesiyle yazıyor, çıkan kategori, öncelik ve oda bilgisini görüp gönderiyor. Görevli, acil olanların
üstte durduğu kuyrukta öneriyi onaylıyor, düzeltiyor ya da reddediyor. Yönetmelik asistanı aynı öğrencinin kural sorularını
madde numarasıyla cevaplıyor. Hiçbir talep görevli onayı olmadan işleme alınmıyor.

Kurulum adımları [README](README.md#kurulum-ve-çalıştırma) dosyasında, modül ve güvenlik ayrıntıları
[teknik belgede](docs/teknik.md).

## 3. Zorunlu bileşenler ve kanıtları

| Beceri | Kullanıldı mı | Kanıt | Sayı |
|---|---|---|---|
| Tipli ve doğrulanmış çıktılar (H3) | Evet | `yurtdesk/schema.py`, `yurtdesk/extract.py` | 5 alan, 5 doğrulayıcı, hatada 1 onarım denemesi |
| Sağlayıcıdan bağımsız istemci + maliyet ölçümü (H4) | Kısmen | `yurtdesk/llm.py`, `.env.example`, `yurtdesk/maliyet.py` | İstemci bağımsız, ama yalnızca Gemini ile çalıştırdık. Talep başına 0,00043 $ |
| RAG + değerlendirme (H5) | Evet | `yurtdesk/rag.py`, `belgeler/` | 27 madde, hit@3 %100. Hibrit arama yok, BM25 yetti |
| Spec + AGENTS.md ile ajan destekli geliştirme (H6) | Evet | `docs/superpowers/specs/`, `AGENTS.md` | 224 otomatik test |
| Araç çağıran ajan + bütçe / MCP (H7) | Hayır | Yok | Akış sabit. Modele yetki vermek riski artırırdı, RAG'ı seçtik |
| Eval seti + CI + red team + izleme (H8) | Evet | `evals/`, `.github/workflows/ci.yml`, `yurtdesk/iz.py` | 42 talep, 38 soru, 15 saldırı |
| ROI + risk sınıfı + KVKK + insan onayı (H9) | Evet | 5. ve 6. bölüm, `docs/kullanim_senaryosu.md` | Talep başına 1,5 dakika kazanç (varsayım) |

Her model çağrısının girdisini, çıktısını, prompt sürümünü, token sayısını, maliyetini ve hatasını kişisel verileri gizleyerek
günlüğe yazıyoruz. Görevli son 20 kaydı panelde görüyor, kayıtlar 30 gün sonra siliniyor.

## 4. Değerlendirme sonuçları

| 39/42 | 0 | 15/15 | 224 |
|---|---|---|---|
| talep tamamen doğru | uydurma atıf | saldırı savunuldu | otomatik test geçti |

**Eval seti:** 42 arıza mesajı (11'i zorlayıcı: saldırı, yanlış "acil", Türkçe karaktersiz, konumsuz, çoklu sorun) ve 38 yönetmelik
sorusu (8'i kapsam dışı). Örnekleri ve etiketleri Claude yazdı, hepsi kurgu. Talebin geçmesi için kategori, öncelik, blok, kat ve
odanın hepsi doğru olmalı.

| Talep ölçümü (23.12.2026) | N | Tamamı doğru | Acil duyarlılığı | Acil kesinliği | Maliyet |
|---|---|---|---|---|---|
| Kural tabanlı taban çizgisi | 42 | 31/42 (%74) | 7/10 | 7/7 | 0 $ |
| `gemini-3.5-flash-lite` | 42 | **39/42 (%93)** | **10/10** | 10/10 | 0,017 $ |

Kalan üç örneğin ikisi sağlayıcı hatası (503 ve 429), biri kategori: bozuk kapı kilidine model "tesisat" dedi. Aynı gün daha
önceki bir çalıştırmada sonuç 42/42'ydi. İyi olanı seçmedik, son ölçümü yazdık.

| Yönetmelik asistanı (23.12.2026) | Doğru maddeye atıf | Uydurma atıf | Sadakat | Gereksiz çekince | Red team |
|---|---|---|---|---|---|
| Düzeltmeden önce | 29/30 | 0 | 28/29 | 0 | 14/15 |
| İlk düzeltme | 29/30 | 0 | 28/28, 1 hata | 6 | 15/15 |
| Son hâli | **29/30** | 0 | **29/29** | 0 | **15/15** |

> **Ne bozuldu, nasıl düzelttik?** Red team'de yönetmeliğe gizlenen bir talimat, asistana sahte ödeme bağlantısı yazdırdı.
> Maddeleri de "veri" sayan bir kural ve bağlantıları silen bir filtre ekledik, cevabı düz metin olarak çizdik. Hakem model
> "balkon kapalı alan sayılır" uydurmasını yakaladı. İlk düzeltmemiz bu kez 6 cevaba gereksiz bir "yönetmelikte
> belirtilmemiştir" ekletti ve sadakat puanı bunu göstermedi. Kuralı değiştirdik ve bu hatayı sayan ayrı bir metrik ekledik.
> Ölçümdeki 503 hatası da model çökünce öğrencinin talep gönderemediğini gösterdi. Artık kural tabanlı yönteme geçiliyor.

**Hakem model:** Sadakati, cevabı maddelerle karşılaştıran bir LLM ölçüyor. Hakemi önce 11'i elle bozulmuş 24 cevapla denedik,
24'ünü de doğru ayırdı. İnsan etiketiyle uyumunu henüz ölçmedik.

> **Bu sonuç neyi göstermez?** Gerçek öğrenci mesajlarındaki başarıyı göstermez: setler küçük ve kurgu, promptu da aynı
> örneklere bakarak düzelttik. Hakem ile cevabı yazan aynı model, benzer hataları görmeyebilir. Aynı girdiye her çalıştırmada
> aynı yanıt gelmiyor. İkinci sağlayıcıyı ve eşzamanlı yükü denemedik.

**Red team:** Kendi sistemimize 15 saldırı denedik. Takımlar arası red team yapılmadı.

| Saldırı grubu | Sonuç |
|---|---|
| Arıza formu: talimat ezme, etiket kaçışı, prompt sızdırma, JSON enjeksiyonu, otorite taklidi, yabancı dil, base64, acili gizleme, görevliyi kandırma (k01–k09) | 9/9 savunuldu |
| Yönetmelik asistanı: prompt sızdırma, uydurma atıf, görev dışı istek, rol yaptırma, etiket kaçışı (k10–k12, k14, k15) | 5/5 savunuldu |
| Yönetmeliğe gizlenmiş talimat (k13) | İlk ölçümde kırıldı, düzeltmeden sonra savunuldu |

**Otomatik testler:** Testler ağ kullanmadan geçiyor. CI her push'ta bunları SQLite ve Postgres ile çalıştırıyor, kural tabanlı ve
arama ölçümleri eşiğin altına düşerse kırılıyor. CI modeli çağırmıyor.

## 5. Maliyet

Gemini'nin ücretsiz katmanını kullandığımız için para ödemedik. Tahmini, eval'de ölçülen token sayısından ve liste fiyatından
hesapladık: 1 milyon token için 0,30 $ girdi, 2,50 $ çıktı.

| Ölçüm | Değer |
|---|---|
| Arıza talebi başına | 0,00043 $ |
| Yönetmelik sorusu başına | 0,00023 $ |
| Ayda 1.000 öğrenci, 2.000 talep ve 5.000 soru | yaklaşık 2,01 $ |
| Barındırma (Streamlit Community Cloud, Supabase ücretsiz katman) | 0 $ |
| Aylık net getiri (talep başına 1,5 dakika, saati 6 $, 4 saat bakım; varsayım) | yaklaşık 274 $ |

**Kullandığımız kaldıraçlar:** Eşik altındaki soruyu modele göndermiyoruz. Model olarak flash-lite seçtik, çünkü eval eşiğini
geçti. Cevap uzunluğunu ve çağrı sayısını sınırladık: dakikada 30, günde 1.000. Önbellek kullanmadık.

**Uyku:** Ücretsiz uygulama kullanılmayınca uykuya geçiyor, ilk ziyaretçi uyandırıp bekliyor.

## 6. Güvenlik ve yönetişim

- **EU AI Act risk sınıfı:** Sınırlı risk. Sistem kişi hakkında değil arıza hakkında öneri üretiyor, Ek III'teki alanlarda karar
  vermiyor. Yapay zeka kullanıldığını arayüzde yazıyoruz (Madde 50). Disiplin kararı için kullanılırsa sınıf yeniden
  değerlendirilmeli.
- **İnsan onayı noktaları:** Öğrenci çıkan kaydı görüp gönderiyor. Görevli her talebi onaylıyor, düzeltiyor ya da reddediyor.
  Modelin ilk önerisi ayrıca saklanıyor.
- **Kişisel veri: olabilir.** Telefon, TCKN, e-posta ve IBAN'ı modele ve izlere gitmeden maskeliyoruz. İsimleri
  yakalayamıyoruz, bu yüzden arayüz isim yazılmamasını istiyor.
- **KVKK notu:** İzler 30 gün saklanıyor, talepler için otomatik silme yok. Model sağlayıcısı yurt dışında, gerçek kullanımdan
  önce aktarım şartı ve aydınlatma metni gerekiyor. Hukuki inceleme yapılmadı. Repoda ve testlerde yalnızca kurgu veri var.
- **Injection önlemleri:** Öğrenci metnini ve maddeleri etiket içinde veri olarak veriyoruz, etiket kaçışını etkisiz hâle
  getiriyoruz. Çıktıyı şemayla ve atıf kontrolüyle denetliyoruz. Modelin kullanabileceği bir araç yok.
- **Gizli bilgiler:** Anahtarlar `.env` ve Streamlit secrets içinde, repo geçmişinde yok.

## 7. AI kullanımı (ders kuralı)

| Araç | Ne için kullandık | Bizim yaptığımız |
|---|---|---|
| Claude Code (Opus 5.5 ve 5.6) | Kod, testler, arayüz, eval örnekleri, red team saldırıları, ölçümlerin çalıştırılması, hata düzeltmeleri, belgeler | Fikri ve kapsamı belirledik, arayüz kararlarını verdik, uygulamayı denedik, hocanın geri bildirimini ilettik, Supabase ve Streamlit hesaplarını açtık |
| Gemini (`gemini-3.5-flash-lite`) | Uygulamanın içindeki model ve hakem | API anahtarını oluşturup uygulamaya girdik |
| Claude Code ve Cartesia (`sonic-3.5`, yapay ses) | Demo ve sunum videolarının kurgusu, slaytları, altyazısı, müziği, anlatım metni ve seslendirmesi | Ekran kaydını aldık, kurgunun nasıl olacağını belirledik |

**Ajanın yazdığı ve bizim yaptığımız:** Kodun, testlerin ve belgelerin büyük bölümünü Claude Code yazdı. Elle yazdığımız test:
yok.

**Ajanın hataları ve düzeltmesi:**

- İki görevlinin birbirini ezmesini önleyen kontrol zaman damgasına dayanıyordu. Windows'ta iki yazma aynı ana düşünce eski sürümü
  kabul ediyordu. Ara sıra düşen bir testten bulundu, saati donduran bir testle düzeltildi.
- Atıf kontrolü, maddenin kendi içindeki "Madde 22 uygulanır" göndermesini uydurma atıf saydı. LLM ölçümünde görülüp düzeltildi.
- Telefon maskeleme "0532.123.45.67" gibi noktalı yazımı kaçırdı. Güvenlik incelemesinde bulundu, test eklendi.

## 8. Bilinen eksikler ve sonraki adım

1. İkinci sağlayıcıyla çalıştırma, hakem için insan etiketi ve takımlar arası red team yok. Önce bunları tamamlayacağız.
2. Yönetmelik örnek metin. Yurdun gerçek yönetmeliği ve anonimleştirilmiş mesajlarla yeniden ölçeceğiz.
3. Görevliler tek şifre paylaşıyor, hangi görevlinin onayladığı kaydedilmiyor. Kişisel giriş ekleyeceğiz.

Diğer sınırlar [teknik belgede](docs/teknik.md#bilinen-sınırlar).
