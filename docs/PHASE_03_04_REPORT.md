# Phase 03–04 · Veritabanı, kimlik doğrulama ve yönetim

**14 Aralık 2026 · Tamamlandı.** PostgreSQL 17.12 üzerinde önce `car_rental_test` kuruldu ve sınandı. Doğrulama sonrasında aynı başlangıç şeması `car_rental_dev` üzerine uygulandı. Her iki ortamda `rental` şeması, sürüm 1 kaydı ve kurulum denetim olayı mevcut. Geliştirme veritabanında test yapılmadı. İlk Admin hesabını yerel operatör oluşturacak.

## Teslim edilenler

- [Kurulum aracı](../scripts/setup_db.py) PostgreSQL 17 psql istemcisini kullanır. Sunucu, yerel adres, 5433 portu, veritabanı ve kullanıcı kimliği kontrol edilir. Elle yazılmış [SQL](../sql/baseline.sql) tek transaction içinde çalışır. Tanınan başlangıç sürümü yeniden uygulanmaz. İlgisiz nesneler silinmedi.
- İki veritabanında 13 tablo, 87 sütun, 13 PK, 15 FK, tekillik ve değer kısıtları, indeksler ve beş rapor görünümü doğrulandı. Araç takvimi çakışmaları, dönüşüm tutarlılığı, tek açık kiralama, ödeme sınırı ve denetim geçmişi için veritabanı korumaları eklendi. `rentals.internal_notes` ilerideki ayrı ALTER TABLE gösterimine bırakıldı.
- Psycopg 3 bağlantıları yerel ortam değişkenlerini kullanır. Servis çağrıları parametreli SQL, işlem sınırları, hata halinde geri alma ve kullanıcıya uygun hata mesajlarıyla çalışır.
- Argon2id için `argon2-cffi` 25.1.0 mevcut sanal ortama kuruldu. İlk Admin oluşturma, giriş, çıkış, bellek içi oturum, Admin ve Staff yetki denetimi, kullanıcı oluşturma ve düzenleme, rol atama, etkinleştirme ve pasifleştirme çalışıyor. Hesap değişiklikleri kilitle sıralanır. Son aktif Admin korunur. Başarılı yönetim değişikliği denetim kaydıyla birlikte kesinleşir.
- PyQt6 giriş ekranı, ana pencere, role göre menüler, aranabilir kullanıcı listesi ve denetim ekranı hazır. İşletme modülleri henüz yalnızca menü ve yer tutucu ekranlardan oluşuyor.

## Doğrulama

**13/13 unittest testi geçti.** Üç çevrimdışı test ve on PostgreSQL testi çalıştırıldı. Testler kurulum tekrarı, yanlış hedefin reddi, FK ve CHECK hataları, geri alma, Argon2id, hatalı giriş, kapalı hesap, ilk Admin parola teyidi, Staff kısıtları, güncel rol denetimi, son Admin, denetim yazma hatası, iki bağlantı arasında kilit ve beş görünümü kapsıyor. Test verileri geri alındı. Test veritabanında kullanıcı, rezervasyon ve ödeme sayıları tekrar sıfır olarak ölçüldü.

PyQt6 uygulamasının gerçek giriş noktası ekransız Qt ortamında açıldı. Test veritabanı üzerinden Admin ve Staff akışları sınandı. Ruff kod ve biçim kontrolleri, modül içe aktarımları ve `pip check` geçti. Yerel `.env`, sanal ortam ve özel belgeler Git dışında tutuldu.

## Yerel kullanım

Proje kökünde PowerShell ile ilk komutu bir kez, ikinci komutu her açılışta çalıştırın.

```powershell
.\.venv\Scripts\python.exe -m scripts.create_admin
.\.venv\Scripts\python.exe -m app
```

En az 12 karakterlik parolayı gizli istemde iki kez girin. Varsayılan hesap veya parola yoktur. [README](../README.md) yeni kurulum ve test komutlarını içerir.

## Sınırlar

İki veritabanının sahibi mevcut yerel giriş hesabıdır. Hesap süper kullanıcı değildir. Yeni PostgreSQL rolü veya SECURITY DEFINER fonksiyonu oluşturulmadı. Bu güvenilir yerel masaüstü modelinde doğrudan SQL erişimi olan veritabanı sahibi servis kontrollerini aşabilir. İstemciyi güvenilmeyen kullanıcılara dağıtmadan önce erişim modeli ayrılmalıdır. Yerel arayüz işlemleri eşzamanlı çalışır. Uzun veritabanı beklemelerinde ekran kısa süre yanıt vermeyebilir.

Operasyonel servisler, tam eşzamanlı kullanım senaryoları, gösterim verisi ve rapor ekranları sonraki aşamalardadır. Phase 05 başlatılmadı.
