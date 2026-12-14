# Phase 07 · Kiralama, ek hizmetler ve ödemeler

Admin ve Staff için rezervasyondan ödemeye kadar olan işlemler tamamlandı. Mevcut veritabanı şeması korundu. Yeni bağımlılık eklenmedi.

- **Reservations → Pick up (OPS-05)** Araç kilitlendikten sonra rezervasyon durumu, zaman aralığı, şube, ehliyet, kilometre, uygunluk ve bekleyen inceleme kontrol edilir. Kiralama açılışı, tarife ve ek hizmet fiyatları ile kilometre aynı işlemde kaydedilir. Fiyat değişmişse personelin güncel tutarı görmesi için formun yeniden açılması gerekir.
- **Rentals → Return vehicle (OPS-05, ENG-05)** İade ilk şubede yapılır. Kilometre aynı kalabilir. Gerçek teslim ve iade zamanları arasındaki her başlayan 24 saat bir gün sayılır. En az bir günlük ücret alınır. Ekler adet başına bir kez hesaplanır. Tutarlar TRY cinsinden Decimal ve ROUND_HALF_UP ile iki basamağa yuvarlanır. Geç iadeyle çakışan rezervasyonlar incelemeye alınır.
- **Extras (OPS-06)** Hizmet ekleme, arama, düzenleme ve pasifleştirme desteklenir. Katalog fiyatları sonradan değişse bile önceki kiralamaların ücretleri korunur.
- **Payments (OPS-07)** İade sonrası tam veya kısmi ödeme, kalan bakiye ve makbuz geçmişi gösterilir. Kiralama kilitlendikten sonra önce istek kimliği, sonra bakiye kontrol edilir. Aynı isteğin tekrarı mevcut makbuzu döndürür. Farklı içerikle kimlik kullanımı ve fazla ödeme reddedilir.

## Doğrulama

Yalnızca PostgreSQL 17.12 üzerindeki `car_rental_test` kullanıldı. **36 mevcut ve 18 yeni testin tamamı geçti.** Bağımsız bağlantılarda teslim ve iptal yarışı, çift teslim, fazla ödeme, bakiye sıfırken tekrar deneme ve farklı kiralamalarda aynı UUID sınandı. Fiyat değişikliği, 24 saat sınırı, gecikme, yetki iptali ve hata durumunda geri alma doğrulandı.

Eşzamanlı işlemler için oluşturulan geçici test şeması kaldırıldı. 11 iş ve kullanıcı tablosu boştu. Kurulu 17 tetikleyicinin tümü etkindi. Ruff, ekransız PyQt6 açılışı ve iki rolün ekran kontrolleri geçti. Manuel kullanıcı testi yapılmadı.

**Varsayım ve sınırlar.** Ehliyet, İstanbul saatine göre son geçerlilik günü dahil araç tesliminde geçerli kabul edildi. Bağlantı kesilirse aynı ödeme penceresinde yeniden deneyin. Pencere kapandıysa yeni ödeme girmeden önce geçmişi kontrol edin. Uygulama ödemeyi kaydeder, banka işlemi yapmaz. Phase 08 başlatılmadı.
