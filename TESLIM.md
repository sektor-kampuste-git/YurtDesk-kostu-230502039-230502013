# YurtDesk: proje teslimi

## Takım

| Ad Soyad | No | GitHub | Sorumluluk |
|---|---|---|---|
| Doğaner Akkül | 230502039 | [doganerakkul](https://github.com/doganerakkul) | _takım dolduracak_ |
| _takım dolduracak_ | 230502013 | _takım dolduracak_ | _takım dolduracak_ |

## Proje

- **Ad:** YurtDesk
- **Tek cümle:** Yurt öğrencilerinin serbest metinle yazdığı arızaları tipli kayda çeviren, yurt kurallarını madde
  göstererek açıklayan ve son kararı görevliye bırakan asistan.
- **Canlı URL:** _yayın adımı sürüyor_
- **Demo videosu:** _eklenecek_
- **Belgeler:** [README](README.md) · [kullanım senaryosu](docs/kullanim_senaryosu.md) · [model kartı](docs/model_karti.md) ·
  [teknik ayrıntılar](docs/teknik.md)

## Zorunlu bileşenler

| Beceri | Kullanıldı mı | Kanıt | Sayı |
|---|---|---|---|
| Tipli çıktı (H3) | Evet | [schema.py](yurtdesk/schema.py), [extract.py](yurtdesk/extract.py) | 5 alan, hatada 1 onarım denemesi |
| Sağlayıcıdan bağımsız istemci ve maliyet (H4) | Kısmen: istemci bağımsız, yalnızca Gemini ile çalıştırıldı | [llm.py](yurtdesk/llm.py), [maliyet.py](yurtdesk/maliyet.py) | talep $0,00043, soru $0,00023 |
| RAG (H5) | Evet | [rag.py](yurtdesk/rag.py) | 27 madde, hit@3 %100 |
| Spec ve AGENTS.md (H6) | Evet | [tasarım](docs/superpowers/specs/2026-11-27-yurtdesk-tamamlama-design.md), [AGENTS.md](AGENTS.md) | 15 test dosyası, 220 ağsız test |
| Araç kullanan ajan / MCP (H7) | Hayır: akış sabit, modele yetki vermek riski artırırdı | [kullanım senaryosu, bölüm 4](docs/kullanim_senaryosu.md) | 0 |
| Eval, CI, red team, iz (H8) | Evet | [evals](evals), [ci.yml](.github/workflows/ci.yml), [kirmizi_takim.py](yurtdesk/kirmizi_takim.py), [iz.py](yurtdesk/iz.py) | 42 talep, 38 soru, 24 hakem örneği, 15 saldırı |
| ROI, risk, KVKK, insan onayı (H9) | Evet | [kullanım senaryosu](docs/kullanim_senaryosu.md), [model kartı](docs/model_karti.md) | bölüm 5 ve 7 |

## Değerlendirme sonuçları

23.12.2026, `gemini-3.5-flash-lite`. Setler sentetiktir. Ham raporlar: [evals/raporlar](evals/raporlar).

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

**Red team:** 15 / 15. İlk çalıştırmada 14 / 15'ti; kırılan saldırı dolaylı injection'dı ve düzeltildi. Saldırıları geliştirme sırasında kendimiz yazdık. **Saldıran takım:** _eşleşme yapılınca eklenecek_

**Hakem kalibrasyonu:** 24 örneğin 11'i elle bozulmuş cevaptır. Hakem kurgu etiketiyle 24 / 24 uyuştu. Bu insan kalibrasyonu yerine geçmez; takım `uv run python -m yurtdesk.eval etiketle` ile etiketleyince kappa hesaplanacak.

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

Kullanım sıklığı, süre ve saat ücreti varsayımdır; token ve çağrı maliyeti ölçümdür.

## Güvenlik ve yönetişim

- **AB Yapay Zeka Yasası:** sınırlı risk (Madde 50 şeffaflık). Gerekçe kullanım senaryosunun 7. bölümünde.
- **KVKK:** telefon, TCKN, e-posta ve IBAN modele gitmeden maskelenir; izler 30 gün saklanır; depoda gerçek kişisel veri yok.
- **İnsan onayı:** her talebi görevli onaylar, düzeltir ya da reddeder.
- **Gizli bilgi:** anahtarlar `.env` ve Streamlit secrets içindedir; depo geçmişinde yoktur.

## AI kullanımı

Kodun, testlerin, eval setlerinin ve belgelerin büyük bölümü Claude Code (Claude Opus 5.5 ve 5.6) ile yazıldı. Ajanın bir
hatası: eşzamanlı düzenlemeyi engelleyen kontrol zaman damgasına dayanıyordu ve Windows'ta aynı ana düşen iki yazmada eski
sürümü kabul ediyordu. Ara sıra düşen bir testten bulundu, saati donduran bir testle yeniden üretilip düzeltildi.
Elle yazılan test: _takım dolduracak; yoksa "yok" yazılacak._

## Bilinen eksikler

1. İkinci sağlayıcıyla çalıştırma ve hakem için insan etiketleri henüz yok.
2. Yönetmelik örnek metindir; gerçek yönetmelik ve gerçek mesajlarla ölçüm yapılmadı.
3. Görevliler tek şifre paylaşır; hangi görevlinin onayladığı kaydedilmez.
