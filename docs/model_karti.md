# Model kartı: YurtDesk v1.0

| Alan | Değer |
|---|---|
| **Sistem / sürüm** | YurtDesk 1.0 |
| **Sahip** | İş: yurt müdürlüğü (pilotta belirlenecek). Teknik: proje takımı (230502039, 230502013) |
| **Tarih** | 23.12.2026 |
| **Amaç** | Arıza mesajını tipli kayda çevirmek; yurt kurallarını madde göstererek açıklamak |
| **Tasarlanmadığı işler** | Acil çağrı hattı yerine geçmek, disiplin kararı vermek, hukuki görüş, öğrenciyi değerlendirmek |
| **Kullanıcılar** | Öğrenci (giriş yok, yalnızca kendi oturumundaki talepleri görür); görevli (paylaşılan şifreyle tüm talepler) |
| **Temel model** | `gemini-3.5-flash-lite`, Google, kapalı model, OpenAI uyumlu uç nokta. Bölge seçimi yok. Ortam değişkeniyle değişir. |
| **Prompt sürümü** | `yurtdesk/extract.py` (e3d8c5f9), `yurtdesk/rag.py` (834a347b); kod, prompt metninin SHA-256 özetinin ilk 8 hanesidir ve her ize yazılır |
| **Veri kaynakları** | `belgeler/` içindeki 27 maddelik örnek yönetmelik; elle güncellenir, kişisel veri içermez |
| **Değerlendirme (23.12.2026)** | Talep: 39 / 42 tam doğru, acil duyarlılığı 10 / 10. Yönetmelik: 29 / 30 doğru atıf, 0 uydurma. Sadakat: 29 / 29. Red team: 15 / 15. Setler sentetiktir. |
| **Bilinen sınırlar** | Birden çok sorun içeren mesajda yalnızca en acili sınıflanır. "Nasıl yapılır" sorularında yönetmelik ayrıntı vermiyorsa cevap da yoktur. İsimler maskelenmez. Setler küçük ve promptu ayarlarken kullanıldı; gerçek mesajlarda başarım daha düşük olabilir. |
| **Risk sınıfı** | AB Yapay Zeka Yasası: sınırlı risk (Madde 50 şeffaflık). Gerekçe ve KVKK: [kullanım senaryosu, bölüm 7](kullanim_senaryosu.md#7-risk-yönetişim-ve-hukuk) |
| **İnsan gözetimi** | Her talebi görevli onaylar, düzeltir ya da reddeder. Modelin ilk önerisi ayrıca saklanır. |
| **Güvenlik önlemleri** | Veri/talimat ayrımı ve etiket kaçışı, şema doğrulama, atıf kontrolü, cevaptan bağlantı silme, girdi sınırı, çağrı bütçesi. Modelin aracı ve yetkisi yoktur. |
| **İzleme** | `veri/izler.jsonl`, 30 gün, görevli panelinde son 20 kayıt. Otomatik uyarı yok. |
| **Maliyet** | talep $0,00043, soru $0,00023. Tavan: varsayılan günde 1.000, dakikada 30 çağrı |
| **Olay yönetimi** | Teknik sahibe bildirilir; `LLM_API_KEY` kaldırılınca model devreden çıkar, uygulama çalışmaya devam eder. Kırılan durum eval setine eklenir. |

## Değişiklik günlüğü

| Tarih | Değişiklik | Sonuç |
|---|---|---|
| 30.11.2026 | İlk LLM ölçümü | Talep 41/42; t39 gereksiz yere acil sayıldı |
| 23.12.2026 | Atıf kontrolü çapraz referansı uydurma saymıyor | Uydurma atıf 0 |
| 23.12.2026 | RAG promptu: maddeler de veri sayılır, adı geçmeyen duruma yorum eklenmez; bağlantı filtresi; maskeleme | Sadakat 28 / 29'dan 29 / 29'a, red team 14 / 15'ten 15 / 15'e |
