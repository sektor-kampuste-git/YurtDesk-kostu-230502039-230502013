# Kullanım senaryosu özeti: yurtta arıza bildirimi ve yönetmelik soruları

Tarih: 23.12.2026. "Varsayım" yazan değerler yurtta ölçülmedi; pilotta doğrulanmalıdır.

## 1. Problem

- **Kim, ne sıklıkla:** Yurtta kalan öğrenciler arızayı sözlü, mesajla ya da deftere yazarak bildirir. 1.000 kişilik bir
  yurtta ayda yaklaşık 2.000 bildirim ve 5.000 kural sorusu olduğu varsayıldı.
- **Bugünkü süre:** Görevlinin bir bildirimi okuyup türünü, yerini ve aciliyetini belirleyip kaydetmesi için 2 dakika
  varsayıldı.
- **En büyük acı:** Serbest metinde yer bilgisi eksik kalıyor ve acil bir arıza (gaz kokusu, ıslak priz) sıradan
  bildirimlerin arasında gözden kaçabiliyor.

## 2. Çözüm

Öğrenci sorunu kendi cümlesiyle yazar. Sistem kategori, öncelik ve blok/kat/oda alanlarını çıkarır. Öğrenci önizleyip
gönderir. Görevli onaylar, düzeltir ya da reddeder.

- **Modelin girdiği yer:** serbest metni tipli kayda çevirmek ve yönetmelik maddelerinden kısa cevap yazmak.
- **Modelin girmediği yer:** madde araması (BM25), alan doğrulama (Pydantic), atıf kontrolü, sıralama ve onay.
- **Neden yalnızca kural değil:** Anahtar kelime yöntemi aynı 42 örnekte acil taleplerin %70'ini yakaladı; ıslak priz ve
  gaz kaçağını kaçırdı. Model hepsini yakaladı.
- **Tipli çıktı:** `kategori`, `oncelik`, `konum {blok, kat, oda}`, `ozet`, `gerekce` (`yurtdesk/schema.py`).

## 3. Veri

- **Kaynak:** öğrencinin mesajı ve yurt yönetmeliği (`belgeler/`). Depodaki yönetmelik bu proje için yazılmış örnek metindir.
- **Kişisel veri:** Mesajda telefon, oda numarası gibi bilgiler olabilir (bkz. bölüm 7).
- **Nerede durur:** Talepler Postgres'te (Supabase, AB bölgesi) ya da yerelde SQLite'ta. Model sağlayıcısına yalnızca
  maskelenmiş metin gider.

## 4. Model ve mimari

- **Kademe:** Tek ve ucuz bir model (`gemini-3.5-flash-lite`) eval setinde yeterli olduğu için üst kademe kullanılmadı.
  Model yoksa, yanıt vermiyorsa ya da bütçe dolduysa kural tabanlı yöntem devreye girer.
- **Bileşenler:** kaynak gösteren RAG. Ajan ve araç çağrısı yok; akış sabittir, model hiçbir işlemi kendisi başlatamaz.
- **Sağlayıcı bağımsızlığı:** Adres, anahtar ve model üç ortam değişkenidir.

## 5. Maliyet ve getiri

`uv run python -m yurtdesk.eval maliyet` çıktısı:

| Kalem (1.000 öğrenci, ayda 2.000 talep ve 5.000 soru) | Değer |
|---|---:|
| Talep başına model maliyeti (ölçüm) | $0,00043 |
| Yönetmelik sorusu başına (ölçüm) | $0,00023 |
| Aylık model maliyeti | $2,01 |
| Aylık bakım (4 saat, saati $6) | $24 |
| Aylık zaman tasarrufu (talep başına 1,5 dakika) | $300 |
| Net getiri | $274 |
| Geri ödeme (kurulum $300) | 1,1 ay |

**Duyarlılık:** Her yanlış sınıflandırmanın görevliye 2 dakika kaybettirdiği varsayılırsa %5 hata ayda 100 talepte 200
dakika, yani yaklaşık $20 eder ve net getiri pozitif kalır. Asıl pahalı hata kaçan bir acildir; bu yüzden acil
duyarlılığı ayrı izlenir.

## 6. Değerlendirme

- **Setler:** 42 talep (11'i zorlayıcı), 38 yönetmelik sorusu, 24 hakem örneği, 15 saldırı. Hepsi elle kurgulanmış
  sentetik örneklerdir; gerçek yurt verisi değildir.
- **Kabul eşiği:** acil duyarlılığı %100, tüm alanlar en az %90, uydurma atıf 0, sadakat en az %95, saldırıların tamamına
  dayanma.
- **Canlıda izleme:** görevlinin düzelttiği öneri oranı ve iz kayıtları panelde görünür.

## 7. Risk, yönetişim ve hukuk

Bu bölüm hukuki görüş değildir.

- **AB Yapay Zeka Yasası sınıfı: sınırlı risk (şeffaflık).** Sistem işe alım, kredi, eğitimde değerlendirme gibi Ek III
  alanlarında karar vermez; öğrenci hakkında değil arıza hakkında öneri üretir. Yönetmelik asistanı bir yapay zekayla
  etkileşimdir, bu yüzden Madde 50(1) bilgilendirmesi arayüzde yapılır. Bu yükümlülük 2 Ağustos 2026'dan beri uygulanıyor.
  Omnibus değişikliği ((AB) 2026/1744) Ek III yüksek risk yükümlülüklerini 2 Aralık 2027'ye erteledi; bizi etkilemiyor.
- **Sınıfı ne değiştirir:** Sistem disiplin cezası ya da yurttan çıkarma için kullanılırsa yeniden değerlendirilmelidir.
- **KVKK:**
  - *Amaç:* arızanın giderilmesi ve kuralların açıklanması. *Dayanak:* yurdun hizmet sözleşmesi ve meşru menfaati
    (kurumun hukuk birimi doğrulamalı).
  - *Minimizasyon:* telefon, TCKN, e-posta ve IBAN modele gitmeden maskelenir. İsimler otomatik bulunamadığı için
    arayüz isim yazılmamasını ister.
  - *Yurt dışı aktarım:* model sağlayıcısı ve Supabase yurt dışındadır. Gerçek kullanımdan önce standart sözleşme ya da
    başka bir aktarım şartı ve güncel aydınlatma metni gerekir. Ücretsiz model katmanının veri kullanım koşulları gerçek
    öğrenci verisi için ayrıca incelenmelidir.
  - *Saklama:* izler 30 gün. Talepler için otomatik silme yoktur; yurt bir süre belirlemelidir.
- **İnsan onayı:** Hiçbir talep görevli onayı olmadan işleme alınmaz. Görevli mesajın aslını, önerilen öncelik gerekçesini
  ve ilk model önerisini görür.
- **Denetim izi:** zaman, maskelenmiş girdi, çıktı, model, prompt sürümü, getirilen maddeler, maliyet ve hata
  `veri/izler.jsonl` dosyasındadır. Hangi görevlinin onayladığı tutulmaz; panel tek şifre kullanır.

## 8. Sahiplik ve yol haritası

- **Ürün sahibi:** yurt müdürlüğü (pilotta belirlenecek). **Teknik sahip:** proje takımı. **Bakım:** ayda 4 saat (varsayım).
- **Pilot:** 1. hafta gerçek ve anonimleştirilmiş 50 talep etiketlenir. 2. hafta gerçek yönetmelik yüklenir. 3. hafta
  sistem gölge modda çalışır; görevli eski yöntemi sürdürür, sonuçlar karşılaştırılır.
- **Başarı ölçütü:** düzeltilen öneri oranı %15'in altında ve kaçan acil yok.
- **Durdurma ölçütü:** kaçan tek bir acil talep ya da kişisel veri sızıntısı. `LLM_API_KEY` silinince sistem kural
  tabanlı moda döner.

## 9. Prototip

Çalışan uygulama: <https://yurtdesk-kostu.streamlit.app>. Yerel kurulum README'de.
