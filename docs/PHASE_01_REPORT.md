# PHASE 01 — Proje Başlatma ve Mimari Tasarım

**14 Aralık 2026 · CENG454 Database Applications · 2026–2027 Güz**

**Durum — Başarıyla tamamlandı.** Her iki kaynak tamamen incelendi. Proje altyapısı oluşturuldu, teknik kararlar belgelendi ve doğrulama kontrolleri gerçekleştirildi. Veritabanları değiştirilmedi. Phase 02 onay bekliyor.

## 1. Gereksinim analizi

[Proje önerisinin](project-proposal.pdf) üç sayfası ve [zorunlu yönetici ek gereksinimi](ADDITIONAL_REQUIREMENTS.md) birlikte değerlendirildi. Kaynaklar ilk incelemede korundu. İlk commit öncesinde önerinin dosya adı düzeltildi. Paylaşım kopyasında öğrenci numaraları kaldırıldı ve adlar ekip etiketleriyle değiştirildi. Özgün belge yerel olarak Git dışında saklandı.

[Gereksinim kaydı](REQUIREMENTS.md) kaynakları, teknik koşulları ve kabul ölçütlerini **32 benzersiz kimlikle** ilgili aşamalara bağlar.

| Kategori | Kimlikler | Sayı |
|---|---|---:|
| Operasyonel işlemler | OPS-01–08 | 8 |
| Raporlama | REP-01–05 | 5 |
| Veritabanı kurulumu ve güncelleme | DDL-01–02 | 2 |
| Yönetici rolü | AR-001 | 1 |
| Kimlik doğrulama ve güvenlik | SEC-01–05 | 5 |
| Teknik ve mimari gereksinimler | ENG-01–07 | 7 |
| Test ve sentetik veri | QA-01–02 | 2 |
| Ekip çalışması | TEAM-01 | 1 |
| Proje başlangıcı | INIT-01 | 1 |
| **Toplam** | | **32** |

### Temel fonksiyonel gereksinimler

- Tek şirketin birden fazla şubesini, araç modellerini ve araçlarını ekleme, arama ve güncelleme. Referanssız kayıtları silme, geçmişi bulunan araçları pasifleştirme.
- Müşteri kaydı, iletişim ve ehliyet bilgileri güncellemesi, rezervasyon ve kiralama geçmişi.
- Şube ve tarih aralığına göre araç arama. Aktif rezervasyon, kiralama ve planlı bakım çakışmalarını dışlama.
- Rezervasyon oluşturma, kaydederken uygunluğu tekrar doğrulama ve iptal.
- Rezervasyonu kiralamaya dönüştürme, teslim ve iade kaydı, kilometre güncelleme ve ücret hesaplama.
- Ek hizmet kataloğu ve kiralamalarla çoktan çoğa ilişki.
- Ödeme kaydı, toplam ücret, ödenen tutar ve kalan bakiye takibi.
- Bakım planlama, tamamlanma kaydı ve araç bazında bakım geçmişi.
- Beş operasyonel ve finansal rapor, yönetici kurulum aracı ve sürümlü şema güncellemesi.
- Gerçekçi sentetik verilerle gösterim, ayrı test veritabanı ve ekip üyelerinin modül bazında ekran, SQL ve test katkıları.

### Zorunlu yönetici gereksinimi

Öğretim görevlisinin AR-001 şartı, kullanıcıları ve sistem işlemlerini yönetecek bir Admin rolüdür. Ek belgedeki öneriler ve proje talimatındaki güvenlik kararları ayrıca SEC-01–05 altında izlenir.

Tasarım Admin ve Staff rollerini, Argon2id parola özetlerini, servis katmanında rol denetimini, kullanıcı oluşturma ve düzenlemeyi, hesap etkinleştirme ve pasifleştirmeyi, rol atamayı, yönetim denetim kayıtlarını, güvenli ilk yönetici oluşturmayı ve role özgü ekranları kapsar. Bu özellikler henüz uygulanmadı.

## 2. Oluşturulan ve değiştirilen dosyalar

Phase 01 çalışmasında **17 yeni dosya oluşturuldu, 1 mevcut dosya güncellendi**. Bu sayı sonradan kaydedilen bu raporu içermez.

```text
car-rental-management/
├── .venv/                       Mevcut
├── app/
│   ├── __init__.py
│   ├── ui/__init__.py
│   ├── services/__init__.py
│   ├── repositories/__init__.py
│   └── db/__init__.py
├── docs/
│   ├── project-proposal.pdf  Mevcut
│   ├── ADDITIONAL_REQUIREMENTS.md  Mevcut
│   ├── REQUIREMENTS.md
│   ├── ARCHITECTURE.md
│   ├── DATABASE_DESIGN.md
│   └── IMPLEMENTATION_PLAN.md
├── sql/migrations/.gitkeep
├── scripts/__init__.py
├── tests/__init__.py
├── .env.example
├── .gitignore                   Güncellendi
├── AGENTS.md
├── README.md
├── requirements.txt
└── pyproject.toml
```

| Dosya | İçerik |
|---|---|
| [AGENTS.md](../AGENTS.md) | Gelecek aşamalar için kalıcı mühendislik kuralları |
| [REQUIREMENTS.md](REQUIREMENTS.md) | İzlenebilir gereksinimler ve varsayımlar |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Katmanlar, güvenlik, işlem ve hata yönetimi |
| [DATABASE_DESIGN.md](DATABASE_DESIGN.md) | Tablolar, ilişkiler, veri tipleri, kısıtlar ve indeksler |
| [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) | Aşamalar, bağımlılıklar, kabul kriterleri ve testler |
| [README.md](../README.md) | Proje tanıtımı ve yerel doğrulama komutları |
| [requirements.txt](../requirements.txt) | Kurulu doğrudan bağımlılıkların sürümleri |
| [pyproject.toml](../pyproject.toml) | Python 3.14 ve Ruff kuralları |
| [.env.example](../.env.example) | Bağlantı değişkenleri ve boş parola alanı |
| [.gitignore](../.gitignore) | Yerel, hassas ve üretilen dosyaların dışlanması |

Teknik proje belgeleri İngilizce, bu sonuç raporu Türkçe hazırlandı.

## 3. Önerilen mimari

Bağımlılıklar PyQt6 arayüzünden servislere, veri erişim katmanına ve veritabanı altyapısına doğru ilerler.

| Katman | Sorumluluk |
|---|---|
| UI — `app/ui/` | Ekranlar, kullanıcı girdileri ve sonuç gösterimi |
| Services — `app/services/` | İş kuralları, yetkilendirme, hesaplamalar ve transaction sınırları |
| Repositories — `app/repositories/` | Manuel parametreli SQL, veri erişimi ve kayıt eşleme |
| Database — `app/db/` | Psycopg 3 bağlantıları, yapılandırma, transaction altyapısı ve veritabanı hataları |

Servisler aynı işlemde tek bağlantı kullanır. Repository katmanı commit yapmaz. Arayüz SQL çalıştırmaz. Uzun işlemler Qt arayüz iş parçacığından ayrılır. Kullanıcı girdisi beklenirken kilit tutulmaz.

### Önerilen yetki matrisi

| İşlem | Admin | Staff |
|---|:---:|:---:|
| Giriş yapma | Evet | Evet |
| Araç ve şube yönetimi | Evet | Evet |
| Müşteri yönetimi | Evet | Evet |
| Rezervasyon ve kiralama | Evet | Evet |
| Bakım ve ödeme işlemleri | Evet | Evet |
| Rapor görüntüleme | Evet | Evet |
| Kullanıcı yönetimi | Evet | Hayır |
| Rol değiştirme | Evet | Hayır |
| Hesap aktivasyonu ve deaktivasyonu | Evet | Hayır |
| Yönetim kayıtlarını görüntüleme | Evet | Hayır |
| Kontrollü şema güncellemesi | Evet | Hayır |

Staff yetkileri onay bekleyen bir varsayımdır. Servis her korumalı işlemde mevcut rolü ve aktiflik durumunu doğrular. Tanımlanmamış işlemler reddedilir. Arayüz bu politikayı yansıtır.

## 4. Önerilen veritabanı tasarımı

Proje önerisindeki 10 iş tablosuna kullanıcı, denetim ve şema sürümü için 3 teknik tablo eklenmesi önerildi. **Toplam 13 tablo** öngörülüyor.

| No | Tablo | Amaç |
|---:|---|---|
| 1 | `branches` | Şubeler |
| 2 | `car_models` | Araç modelleri ve güncel tarifeler |
| 3 | `cars` | Araçlar ve kilometre bilgileri |
| 4 | `customers` | Müşteri ve ehliyet bilgileri |
| 5 | `reservations` | Rezervasyon kayıtları |
| 6 | `rentals` | Kiralama, teslim ve iade |
| 7 | `maintenance_records` | Bakım kayıtları |
| 8 | `extras` | Ek hizmet kataloğu |
| 9 | `rental_extras` | Kiralama ve ek hizmet ilişkileri |
| 10 | `payments` | Ödemeler |
| 11 | `users` | Kullanıcı hesapları ve roller |
| 12 | `admin_audit_log` | Yönetim işlemleri geçmişi |
| 13 | `schema_migrations` | Veritabanı şema sürümleri |

### Önerilen raporlama görünümleri

| Görünüm | Rapor |
|---|---|
| `monthly_revenue` | Aylık gelir |
| `popular_models` | Popüler araç modelleri |
| `overdue_rentals` | Gecikmiş kiralamalar |
| `rental_balances` | Ödenmemiş bakiyeler |
| `branch_activity` | Şube bazlı kiralama faaliyetleri |

Her tablo için sütunlar, veri tipleri, PK, FK, UNIQUE, CHECK, NULL kuralları ve indeks önerileri belgelendi. Görünümler tablo sayısına dahil edilmedi. Henüz hiçbir tablo veya görünüm oluşturulmadı.

## 5. Önemli teknik kararlar ve gerekçeleri

| Karar | Gerekçe |
|---|---|
| Manuel parametreli SQL, ORM ve sorgu üretici kullanılmaması | Ders gereksinimlerine uyum ve güvenli veri bağlama |
| Katmanlı mimari | Bakım, test ve ekip çalışmasının kolaylaştırılması |
| Python Decimal ve PostgreSQL NUMERIC(12,2) | Parasal değerlerde kesin hesaplama ve saklama |
| Argon2id | Parolaların benzersiz salt ile güvenli şekilde özetlenmesi |
| Servis katmanında RBAC | Arayüzden bağımsız yetkilendirme |
| SELECT ... FOR UPDATE | Aynı araç üzerindeki eşzamanlı işlemlerin kontrolü |
| Kiralama anında fiyat kaydı | Geçmiş ücretlerin korunması |
| Sürümlü migration | Kontrollü şema değişikliği |
| unittest | Proje önerisindeki test teknolojisine uyum |

### Rezervasyon çakışmalarının önlenmesi

1. Read Committed seviyesinde transaction başlatılır ve kullanıcının yetkisi doğrulanır.
2. İlgili araçlar kimlik sırasıyla kilitlenir. Ardından ilgili alt kayıtlar kilitlenir.
3. Kilit alındıktan sonra ayrı bir sorguyla şube, aktiflik, rezervasyon, kiralama ve bakım çakışmaları tekrar kontrol edilir.
4. Başlangıcı diğer aralığın bitişinden önce, bitişi diğer aralığın başlangıcından sonra olan aralıklar çakışır. Bitişik aralıklara izin verilir.
5. Uygunluk devam ediyorsa değişiklikler birlikte kaydedilir. Başarılı işlem commit, başarısız işlem rollback ile tamamlanır.

Arama sonucu tek başına kayıt izni vermez. Aynı protokolün bütün yazma yollarında uygulanması gerekir. Tasarım PostgreSQL 17'nin [satır kilitleme](https://www.postgresql.org/docs/17/explicit-locking.html) ve [transaction isolation](https://www.postgresql.org/docs/17/transaction-iso.html) davranışlarını dikkate alır.

### Fiyatlar, ödeme ve hata yönetimi

Araç tarifesi ve ek hizmet fiyatları teslim sırasında kiralamaya kopyalanır. Katalog değişiklikleri geçmiş ücretleri etkilemez. Ödeme işleminde kiralama kilitlenir, kalan tutar yeniden hesaplanır ve benzersiz istek kimliğiyle mükerrer kayıt önlenir. Commit sonucu belirsizse işlem tekrarlanmadan önce kayıt doğrulanır. Hatalar kullanıcıya güvenli mesajlarla iletilir. Günlüklere hassas veri yazılmaz.

### Güvenli yönetim ve şema değişikliği

Yetkili yerel operatör ilk kurulumu PostgreSQL 17 psql üzerinden yürütür. Şema ve uygulama yönetim yetkileri ayrı tutulur. İlk Admin, hesap tablosu boşken tek kullanımlık komut ve gizli parola girişiyle oluşturulur. Varsayılan parola bulunmaz. Hesap değişiklikleri ortak işlem kilidiyle sıralanır ve son aktif Admin korunur. Başarılı yönetim işlemiyle denetim kaydı birlikte kaydedilir. Başarısız ve reddedilen girişimler mümkünse ayrı bir işlemde kaydedilir.

Başlangıç şemasında `rentals.internal_notes` bulunmayacak. İsteğe bağlı bu sütun daha sonra ayrı, sürümlü bir `ALTER TABLE` migration işlemiyle eklenecek. Böylece dersin şema güncelleme gereksinimi gösterilebilecek.

## 6. Varsayımlar ve açık konular

| ID | Önerilen varsayım | Karara bağlanacak konu |
|---|---|---|
| A1 | Başlangıç dahil, bitiş hariç aralık ve Europe/Istanbul saat dilimi | Tarih hassasiyeti, bitiş gününün kapsamı ve saat dilimi |
| A2 | Belirli bir araca rezervasyon yapılır, teslim için rezervasyon gerekir ve iade aynı şubeye yapılır | Rezervasyonsuz kiralama, şube transferi ve farklı şubeye iade |
| A3 | Başlayan her 24 saat bir gün sayılır. En az bir gün ücret alınır. Ek hizmetler birim başına bir kez ücretlendirilir. İade sonrası kısmi ödeme kabul edilir. | Para birimi, tarife kaynağı, ödeme zamanı, iki basamaklı yuvarlama, depozito, geri ödeme ve gecikme cezaları |
| A4 | Gelir ödeme ayına, popülerlik teslim sayısına ve şube faaliyeti teslim şubesine göre hesaplanır. Gecikme açık kiralamaları, borç raporu ödenmemiş iadeleri kapsar. | Gelir tanıma yöntemi, rapor dönemleri ve metrikler |
| A5 | Admin bütün operasyonel yetkilere sahiptir. Staff tüm raporlara erişebilir, kullanıcı ve sistem yönetimi yapamaz. Şube kısıtı yoktur. | Yetki sınırları, sistem işlemleri, hesap kurtarma, kurulum izinleri ve yönetici modülünün ekip sorumlusu |
| A6 | Geciken kiralamalar ve süresi geçmiş tamamlanmamış bakımlar yeni tahsisleri engeller. Gerçek iadeler kaydedilebilir. | Etkilenen rezervasyonların ele alınması ve araç değişikliği |
| A7 | Plaka, şube kodu, kullanıcı adı ve ehliyet kimliği normalize edilerek benzersiz tutulur. İade kilometresi teslim değerinden büyüktür. | Benzersizlik kapsamı ve sıfır kilometrelik kullanımın kabulü |

Bu varsayımlar Phase 02 tasarım incelemesinde değerlendirilecek.

## 7. Doğrulama sonuçları

### Geliştirme ortamı

Windows ve PowerShell ortamında proje içindeki .venv incelendi.

| Bileşen | Tespit edilen sürüm | Durum |
|---|---|---|
| Python | 3.14.0 | Doğrulandı |
| PyQt6 | 6.12.1 | Doğrulandı |
| Psycopg | 3.3.10 | Doğrulandı |
| Psycopg Binary | 3.3.10 | Doğrulandı |
| python-dotenv | 1.2.4 | Doğrulandı |
| Faker | 40.69.0 | Doğrulandı |
| Ruff | 0.17.7 | Doğrulandı |
| argon2-cffi | Kurulu değil | Onay bekliyor |

Beş doğrudan bağımlılığın sürümleri kurulu paketlerle eşleşti. Psycopg binary bileşeni ayrıca kontrol edildi. Argon2id için planlanan argon2-cffi kurulmadı ve bağımlılık listesine eklenmedi. Kurulumdan önce onay gerekecek.

### Proje kontrolleri

| Kontrol | Sonuç |
|---|---|
| Her iki kaynak dokümanın tamamen okunması | Başarılı |
| Orijinal dosyaların SHA-256 bütünlük kontrolü | İki kaynak da değişmedi |
| Ruff lint | Başarılı |
| Ruff format kontrolü | Başarılı |
| Python paket import kontrolleri | Başarılı |
| Paket iskeleti | Yedi başlangıç dosyası yalnızca açıklama içeriyor |
| TOML yapılandırması | Geçerli, Python hedefi py314 |
| 32 benzersiz gereksinim kimliği ve aşama eşlemesi | Doğrulandı |
| 13 tablo tanımı | Doğrulandı |
| Rapor öncesindeki 27 yerel dokümantasyon bağlantısı | Doğrulandı |
| .env.example hedefleri ve boş parola | Doğrulandı |
| Git ignore kuralları ve istisnaları | Başarılı |
| unittest keşfi | 0 test bulundu. Bu aşamada beklenen sonuç |

Yapılandırmada her iki hedef PostgreSQL 17, localhost, 5433 portu ve yerelde belirlenen DB_USER hesabını kullanıyor. Geliştirme hedefi car_rental_dev, test hedefi car_rental_test olarak ayrıldı. Veritabanlarına yeniden bağlantı kurulmadı. Sunucu sürümü, çalışma zamanı yetkileri, bağlantı ve işlevsel davranış bu aşamada test edilmedi.

### Git ve kapsam kontrolleri

- Aktif dal main. GitHub origin bağlantısı yapılandırılmış. Depoda henüz commit yok.
- .venv, .env ve yerel türevleri, önbellekler, loglar, anahtarlar, IDE ayarları ve yedekler dışlandı. .env.example ve gelecekteki SQL migration dosyaları Git tarafından izlenebilir.
- İş mantığı, GUI ekranları veya kimlik doğrulama uygulanmadı.
- SQL şema dosyası çalıştırılmadı. Tablo oluşturulmadı veya değiştirilmedi. Seed verisi eklenmedi.
- Bağımlılık kurulmadı. PostgreSQL 14 ve sistem ayarlarına müdahale edilmedi.
- Commit veya push yapılmadı.

## 8. Potansiyel riskler

| Risk | Önem | Önerilen önlem |
|---|---|---|
| Eşzamanlı rezervasyon çakışmaları | Yüksek | Ortak kilitleme protokolü ve bağımsız bağlantılarla test |
| Yetkisiz yönetici işlemleri | Yüksek | Servis katmanı yetkilendirmesi ve denetim kaydı |
| Doğrudan SQL ile iş kurallarının aşılması | Yüksek | Asgari veritabanı yetkileri ve ek veritabanı kontrollerinin değerlendirilmesi |
| Test işlemlerinin geliştirme veritabanına yönelmesi | Yüksek | Yazmadan önce hedef veritabanı, port ve sürüm doğrulaması |
| Geçmiş fiyatların değişmesi | Yüksek | Kiralama fiyatlarının sabitlenmesi |
| Son aktif Admin hesabının devre dışı bırakılması | Yüksek | Transaction içinde eşzamanlı değişikliklere karşı aktif yönetici kontrolü |
| Belirsiz ücret hesaplama kuralları | Orta | Phase 02'de iş kurallarının kesinleştirilmesi |
| Eksik Argon2id bağımlılığı | Orta | Onay sonrasında bağımlılığın eklenmesi |
| Yönetici modülünün ekip sorumluluğu | Orta | Görev dağılımının güncellenmesi |

## 9. Önerilen sonraki adımlar

Proje önerisindeki altı haftalık takvim korunarak dokuz geliştirme aşaması planlandı.

| Aşama | İçerik | Durum |
|---|---|---|
| 01 | Project Initialization and Architecture | Tamamlandı |
| 02 | ER Model and Database Design Review | Onay bekliyor |
| 03 | Database Foundation and Data Preparation | Planlandı |
| 04 | Authentication and Administration | Planlandı |
| 05 | Fleet and Customer Management | Planlandı |
| 06 | Availability, Reservations and Maintenance | Planlandı |
| 07 | Rentals, Extras and Payments | Planlandı |
| 08 | Reporting, Schema Upgrade and Integration | Planlandı |
| 09 | Testing, Demonstration and Final Delivery | Planlandı |

### Phase 02 için önerilen kapsam

- diagrams.net ile ER diyagramının hazırlanması.
- 13 tablonun ilişkilerinin kesinleştirilmesi, kardinalite ve normalizasyon incelemesi.
- PK, FK, UNIQUE ve CHECK kurallarının gözden geçirilmesi.
- Yönetici yetki matrisinin ve kurulum izinlerinin kesinleştirilmesi.
- Yedi tasarım varsayımının değerlendirilmesi ve ekip sorumluluklarının netleştirilmesi.

**Phase 01 tamamlandı. Phase 02 başlatılmadı ve açık onay bekliyor.**
