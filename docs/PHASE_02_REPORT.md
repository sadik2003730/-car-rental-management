# Phase 02 — Varlık ilişki modeli ve ilişkisel veritabanı tasarımı

**14 Aralık 2026 · CENG454 · Durum: Tasarım incelemesi tamamlandı.**

Phase 01 için proje danışmanının onayı alındı. [Proje önerisi](project-proposal.pdf), [zorunlu yönetici gereksinimi](ADDITIONAL_REQUIREMENTS.md), mühendislik talimatları ve önceki tüm proje belgeleri incelendi. **13 tablo, 87 sütun ve 15 yabancı anahtar** içeren başlangıç modeli kesinleştirildi. Beş raporlama görünümü bu sayıya dahil değildir. Phase 03 başlatılmadı.

## 1. Teslimatlar

| Dosya | Sonuç |
|---|---|
| [ER_DIAGRAM.drawio](ER_DIAGRAM.drawio) | diagrams.net için düzenlenebilir tablo grupları, alanlar, anahtarlar, bağlantılar ve çokluklar |
| [ER_DIAGRAM.svg](ER_DIAGRAM.svg) | Aynı modelin ölçeklenebilir görseli |
| [RELATIONAL_SCHEMA.md](RELATIONAL_SCHEMA.md) | Tüm sütunlar, veri tipleri, zorunluluk, PK, FK, UNIQUE, CHECK ve denetim olayı kuralları |
| [DESIGN_DECISIONS.md](DESIGN_DECISIONS.md) | Onaylı A1–A7 kararları, teknik tercihler ve senaryo incelemeleri |
| [PROJECT_STATUS.md](PROJECT_STATUS.md) | Devralma bilgileri, mevcut aşama, açık işler ve onay sınırı |
| [PHASE_02_REPORT.md](PHASE_02_REPORT.md) | Bu aşamanın Türkçe sonuç raporu |

[DATABASE_DESIGN.md](DATABASE_DESIGN.md), [ARCHITECTURE.md](ARCHITECTURE.md), [REQUIREMENTS.md](REQUIREMENTS.md) ve [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) yeni kurallarla uyumlu hale getirildi. [README.md](../README.md) güncel tasarıma yönlendiriyor. [AGENTS.md](../AGENTS.md) sonraki her aşamada durum belgesinin ve model değiştiğinde iki diyagramın güncellenmesini istiyor. Phase 01 raporu tarihsel kayıt olarak korundu.

## 2. Onaylı iş kararları

| Karar | Uygulamada geçerli kural |
|---|---|
| A1 | Europe/Istanbul kullanılır. Başlangıç dahil, bitiş hariçtir. Bitişik rezervasyonlar geçerlidir. |
| A2 | Belirli bir araç rezerve edilir. Teslim almak için rezervasyon gerekir. Araç ilk teslim şubesine iade edilir. |
| A3 | Para birimi TRY'dir. Başlayan her 24 saat ücretlendirilir ve en az bir gün alınır. Ek hizmetler seçilen miktar kadar bir kez ücretlendirilir. Decimal ile iki basamakta ROUND_HALF_UP kullanılır. İadeden sonra kısmi ödeme yapılabilir. Depozito, para iadesi ve ayrı gecikme cezası kapsam dışındadır. |
| A4 | Gelir ödeme ayına, model popülerliği teslim alma sayısına göre hesaplanır. |
| A5 | Admin, Staff işlemlerini de yapabilir. Staff kullanıcıları, rolleri, denetim kayıtlarını veya şema yükseltmelerini yönetemez. |
| A6 | Gecikmiş kiralama veya süresi dolmuş ve tamamlanmamış bakım, araç için yeni tahsisleri engeller. Etkilenen rezervasyonları personel değerlendirir. |
| A7 | İade kilometresi teslim kilometresine eşit veya daha büyük olabilir. Sıfır mesafeli kiralama geçerlidir. |

A7, önceki katı artış varsayımının yerini aldı. Sıfır kilometre farkı, asgari bir günlük ücreti ortadan kaldırmaz.

## 3. İlişkisel model ve normalizasyon

| Alan | Tablolar | Ana ilişkiler |
|---|---|---|
| Filo | branches, car_models, cars, maintenance_records | Her araç bir şubeye ve bir modele bağlıdır. Araç başına sıfır veya daha fazla bakım kaydı olabilir. |
| Müşteri ve kiralama | customers, reservations, rentals | Rezervasyon bir müşteri, araç ve şubeye bağlıdır. Rezervasyondan en çok bir kiralama doğar. Her kiralama bir rezervasyon gerektirir. |
| Hizmet ve tahsilat | extras, rental_extras, payments | Ara tablo çoktan çoğa ilişkiyi sağlar. Kiralama başına birden fazla ödeme mümkündür. Her tahsilatın kaydeden kullanıcısı vardır. |
| Yönetim | users, admin_audit_log, schema_migrations | İşlemi yapan kullanıcı, hedef kullanıcı ve yükseltmeyi uygulayan kullanıcı ayrı bağlantılardır. İlk kurulum ve ilk Admin süreci için sınırlı NULL istisnaları vardır. |

- **Anahtarlar.** On bir tablo otomatik bigint kimliği kullanır. Ek hizmet satırının PK'si (rental_id, extra_id), şema geçmişinin PK'si version alanıdır. Kiralama ile rezervasyon arasındaki birleşik FK, araç değişimini engeller. Tekil reservation_id bir rezervasyonun iki kez dönüştürülmesini önler. Geçmişe bağlı silme ve anahtar değişiklikleri kısıtlanır.
- **Üçüncü normal form.** Anahtar bağımlılıkları tablo bazında incelendi. Müşteri ve model bilgileri kiralamaya kopyalanmaz. Ek hizmet miktarı ve anlaşılmış fiyat birleşik anahtarın tamamına bağlıdır. Rezervasyon şubesi, teslim anındaki tarife ve hizmet fiyatları geçmiş işlemin gerçekleridir. Araç kimliğinin kiralamada da tutulması tek açık kiralama indeksini destekler. Birleşik FK iki kaydın tutarlılığını korur.
- **Hesaplanan değerler.** Önceki tasarımdaki billed_days ve base_charge alanları saklanmaz. Süreden ve sabitlenmiş tarifeden hesaplanır. Nihai total_charge iade anında sabitlenir. Ödenen tutar ve bakiye tahsilatlardan türetilir.
- **NULL ve özel değerler.** Zorunlu alanlar NOT NULL olarak tanımlanır. CHECK ifadesinin bilinmeyen sonuç vermesi yeterli koruma sağlamaz. Açık kiralamada iade zamanı, kilometre ve nihai ücret birlikte boş, kapalı kiralamada birlikte dolu olmalıdır. Tarihler sonlu olmalıdır. numeric(12,2) değerlerinde NaN, sonsuzluklar ve aralık dışı değerler reddedilir. Tarife ve tahsilat pozitif, ek hizmet bedeli sıfır veya pozitiftir.
- **İndeksler.** Tüm FK erişim yolları kontrol edildi. Birincil ve tekil anahtar indekslerine ek olarak araç ve zaman, müşteri geçmişi, bekleyen incelemeler, bakım, ödeme, yönetici ve denetim sorguları için indeksler belirlendi. Araç başına yalnız bir açık kiralamaya izin veren kısmi tekil indeks öngörüldü. Gerçek performans ileride ölçülecek.
- **Sürüm yönetimi.** İlk şemada rentals.internal_notes bulunmaz. Bu alan Phase 08'de ayrı bir sürümlü ALTER TABLE işlemiyle, boş bırakılabilir text sütunu olarak eklenecek.

## 4. İşlem sınırları ve senaryo incelemeleri

Aşağıdaki sonuçlar tasarım üzerinden adım adım incelenen beklenen davranışlardır. Canlı PostgreSQL testi yapılmadı.

| Senaryo | Beklenen sonuç |
|---|---|
| İptal ve teslim alma yarışı | Araç kilidini alan ilk geçerli işlem kesinleşir. Bekleyen işlem durumu yeniden okur. İptal edilen rezervasyon dönüştürülemez, dönüştürülen rezervasyon iptal edilemez. |
| Dönüşüm ve hata | Onaylı rezervasyon, doğru araç ve şube doğrulanır. Durum, kiralama, ek hizmetler, fiyatlar ve kilometre tek işlemde kaydedilir. Ara hata tüm adımları geri alır. |
| Gecikmiş iade veya bakım | Saat 11.00'de bitmesi gereken işlem 12.30'da biterse 11.00 rezervasyonu incelemeye alınır. Tam 12.30'da başlayan rezervasyon fiili gecikmeyle çakışmaz. Gerçek iade veya bakım kapanışı kaydedilebilir. |
| Aynı araca eşzamanlı rezervasyon | İki oturum boş takvim görse bile önce araç satırı kilitlenir. Bekleyen oturum kilitten sonra yeni sorgu çalıştırır. Çakışan iki kayıt birlikte kesinleşemez. İlk işlem geri alınırsa ikincisi ilerleyebilir. Bakım da aynı kilidi kullanır. |
| Yinelenen ödeme | 1050,00 TRY borca 400,00 ve 650,00 TRY tahsil edilir. İkinci ödeme aynı UUID ve aynı içerikle tekrar gelirse bakiye sıfır olsa da mevcut makbuz döner. Farklı içerik reddedilir. |
| Eşzamanlı ödeme | 1050,00 TRY borca iki ayrı 700,00 TRY talebi gelirse ilki sonrası 350,00 TRY kalır. İkinci işlem kalan bakiyeyi aşar ve reddedilir. |
| Eşzamanlı yönetici değişiklikleri | İlk yönetici bir kez oluşturulur. İki yönetici aynı anda birbirini pasifleştirmeye veya kendi rollerini düşürmeye çalışırsa güncel yetki ve kalan aktif Admin sayısı tekrar kontrol edilir. Son aktif Admin korunur. |
| Geçersiz durumlar | Eksik kapanış alanları, yanlış şube, azalan kilometre, sıfır ödeme, geçersiz özel sayılar, tekrar açma ve eksik denetim bilgileri reddedilir. |

**Teknik tercihler.** Read Committed altında araçlar kimlik sırasıyla kilitlenir. Kilit sonrasında güncel veriler ayrı bir sorguyla okunur. Arama sonucu tek başına kayıt hakkı vermez. Teslim zamanı rezervasyon aralığında olmalı ve planlanan bitiş rezervasyon sonundan alınmalıdır. Gecikme boyunca uyarı canlı hesaplanır. Kapanışta gerçekten etkilenen rezervasyonlara review_required yazılır. Personel tekrar kontrol edip onaylar veya iptal ederek yeniden rezervasyon yapar. Süresi geçen kayıt doğrudan kiralamaya çevrilemez.

**Fiyat ve rapor kontrolleri.** Günlük 900,00 TRY ve iki adet 75,00 TRY ek hizmet için tam 24 saat 1050,00 TRY, 24 saat bir saniye 1950,00 TRY tutar. Sonraki fiyat değişikliği geçmiş tahsilatı etkilemez. Ödeme kimliği bakiye kontrolünden önce incelenir. Aynı isteğin tutarı, kiralaması, yöntemi ve kaydeden kullanıcısı karşılaştırılır. Gelir, model popülerliği, gecikmiş kiralamalar, borçlar ve şube hareketleri için beş görünüm planlandı. Çift sayımı önlemek için hizmetler ve ödemeler ayrı toplanır.

## 5. Yetkilendirme, sahiplik ve denetim

Mevcut veritabanı sahibinin kimliği proje bilgisinden alındı. Canlı sahiplik ve yetki sorgusu yapılmadı. [Yetki planında](ARCHITECTURE.md#database-ownership-and-least-privilege) mevcut sahibin yalnızca kontrollü kurulum ve yönetim için tutulması öngörülüyor. Sahip hesabıyla masaüstü uygulaması çalıştırılmayacak. Uygulamadaki Admin rolü otomatik olarak PostgreSQL yönetim yetkisi vermez.

- Her ortam için ayrı ve sınırlı çalışma hesabı önerildi. Yalnızca ilgili veritabanına bağlantı, gerekli şemaya erişim, onaylı okumalar ve dar kapsamlı işlem çağrıları verilecek.
- Şema sahibi için oturum açamayan bir rol, kurulum ve yükseltme için yetkili operatör, kullanıcı yönetimi için ayrı sınırlı erişim önerildi. PUBLIC ve devralınan izinler ayrıca incelenecek.
- Servis her işlemde kullanıcı durumunu ve rolünü yeniden doğrulayacak. İlk Admin dahil hesap değişikliklerinde ortak işlem kilidi, sonrasında sıralı kullanıcı kilitleri kullanılacak. Argon2id ve varsayılan parolasız ilk kurulum tasarımı korunuyor.
- Başarılı yönetim değişikliği ve denetim kaydı aynı transaction içinde yazılacak. Denetim kaydı başarısız olursa değişiklik geri alınacak. Reddedilen veya başarısız işlemler geri alma sonrasında ayrı işlemde kaydedilecek. Parola, özet ve bağlantı bilgileri günlüğe yazılmayacak.
- Çalışma hesapları denetim satırlarını değiştiremeyecek, silemeyecek veya tabloyu boşaltamayacak. Veritabanı sahibine karşı bağımsız kanıt için ileride ayrıca korunan dış kayıtlar gerekebilir.

## 6. Doğrulama ve kapsam

| Kontrol | Sonuç |
|---|---|
| Kaynaklar ve kararlar | 32 gereksinim kimliği korundu. A1–A7 kararları gereksinim ve karar belgelerinde eşleştirildi. |
| İlişkisel katalog ve iki ER dosyası | 13 tablo, 87 sütun, 15 FK, tipler, anahtar etiketleri, NULL işaretleri ve her bağlantının iki ucundaki çokluklar karşılaştırıldı. |
| XML ve yerleşim | Başlık ile name alanının aynı kimliği kullanması düzeltildi. Tekil hücre kimlikleri, gruplar, bağlantı noktaları ve çizgiler doğrulandı. Tablo çakışması, tablo içinden geçen bağlantı veya kesişen ilişki çizgisi bulunmadı. SVG görsel olarak incelendi. |
| Düzenlenebilirlik | drawio dosyası yerel XML olarak ayrıştırıldı. Düzenlenebilir metin ve bağlantılar kontrol edildi. diagrams.net uygulamasında elle açıp kaydetme testi yapılmadı. |
| Python 3.14.0 ve Ruff | Lint ve biçim kontrolleri geçti. |
| unittest keşfi | 0 test bulundu. Mevcut iskelette çalıştırılabilir test yok. |
| Depo kontrolü | Yerel belge bağlantıları, farklar, Git dışlama kuralları ve commit kapsamı kontrol edildi. Gizli değer, özel belge veya ortam dosyası eklenmedi. |

Veritabanına bağlanılmadı. DDL çalıştırılmadı. Tablo, rol, yetki veya sistem ayarı değiştirilmedi. Bağımlılık kurulmadı. İş mantığı veya arayüz geliştirilmedi.

## 7. Açık riskler ve sonraki adım

1. Gerçek sahiplik, mevcut ayrıcalıklar ve rol üyelikleri doğrulanmalı. Paylaşılan masaüstü bağlantısı tek başına son kullanıcı kimliğini kanıtlamaz. Güvenilmeyen istemciler için ayrı kimlikler veya güvenilir servis gerekir.
2. Kilit sırası, eşzamanlılık, ödeme tekrarları, başarısız denetim kaydı ve geri alma davranışı ayrı bağlantılarla car_rental_test üzerinde sınanmalı. İndeks maliyeti ve seçicilik sentetik veriyle ölçülmeli.
3. Yönetici erişimi kaybolduğunda uygulanacak kurtarma prosedürü ve ortak işlerin sorumluları netleştirilmeli. Yönetim, ortak altyapı ve modüller arası raporlama için ekip geçici olarak ortak sorumludur.
4. Argon2id için argon2-cffi kurulumu ayrı onay bekliyor. İlk şemaya iç notlar eklenmemeli.

**Phase 03 yalnızca açık onaydan sonra başlayabilir.** Sonraki çalışma için [proje durumu](PROJECT_STATUS.md) esas alınmalı.
