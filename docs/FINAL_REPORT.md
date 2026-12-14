# Faz 09 · Araç kiralama sistemi teslim raporu

Route, tek şirketin birden fazla şubesini yöneten Python 3.14 ve PyQt6 masaüstü uygulamasıdır. [32 gereksinimin doğrulama matrisi](REQUIREMENTS_VERIFICATION.md), [kurulum](../README.md) ve [sunum akışı](DEMO_GUIDE.md) teslim kapsamındadır.

## Tamamlanan işlevler

- Admin ve Staff için Argon2id ile giriş, oturum kontrolü ve servis katmanında yetkilendirme. Admin kullanıcıları, rolleri, etkinlik durumunu, işlem günlüğünü ve şema yükseltmesini yönetir. Son etkin Admin korunur.
- Şube, model, araç, müşteri ve ek hizmet yönetimi. Müşteri geçmişi, müsaitlik, rezervasyon, iptal, bakım, gecikme incelemesi, araç teslimi ve iade işlemleri.
- TRY tutarları için Decimal ve NUMERIC, başlayan her 24 saat için bir günlük ücret, miktar başına tek seferlik ek hizmet ücreti ve geçmiş fiyatların korunması. İade sonrasında kısmi veya tam tahsilat ve yinelenen istek denetimi.
- PostgreSQL 17 üzerinde 13 tablo, 15 dış anahtar, elle yazılmış SQL, işlem kilitleri ve beş rapor. Aylık gelir, model popülerliği, gecikmeler, açık bakiyeler ve şube hareketleri gösterilir. Ayrı v2 yükseltmesi `rentals.internal_notes` alanını ekler. Faker ile tekrarlanabilir sentetik veri yüklenebilir.

## Son düzenlemeler ve doğrulama

Dar pencerelerde tablo kaydırması, tutar hizalaması, durum renkleri, boş arama sonuçları ve form boyutları iyileştirildi. Teslim zamanı gelen rezervasyonlar listenin başına alındı. **Pickup window** filtresi ve yenileme yönlendirmesi eklendi. Tarih aralığı İstanbul saatine göre değerlendirilir.

| Kontrol | Sonuç |
|---|---|
| unittest | PostgreSQL 17.12 üzerinde yalnızca `car_rental_test` kullanıldı. Son koşuda 65/65 test 49,443 saniyede geçti. Atlanan test yok. |
| Eşzamanlılık | Ayrı bağlantılarda çakışan rezervasyonlar, bakım, iptal ve teslim yarışı, yinelenen ödemeler ve son Admin koruması sınandı. Yarış testleri kendi geçici şemalarını kaldırdı. |
| Veri bütünlüğü | 11 kullanıcı ve işletme tablosunda sıfır satır kaldı. 17 uygulama tetikleyicisi ve dış anahtar tetikleyicileri etkin. Doğrulanmamış kısıt ve geçici yarış şeması yok. Testte yalnızca v1 kurulum kaydı ve ilgili denetim olayı kaldı. |
| Arayüz | Uygulama giriş noktası, rollere göre gezinme, 11 ekran, formlar ve raporlar ekran dışı Qt ile kontrol edildi. 1120×760 ve 900×620 boyutları incelendi. Yeni arama testinde Qt olay sırası düzeltildi. Canlı Windows kabulü bekliyor. |
| Kod ve sunum | Ruff ve biçim denetimi geçti. Altı doğrudan bağımlılık sabit sürümlerle eşleşti. `pip check` sorun bulmadı. Kılavuzdaki 12 salt okunur sorgu geçici v2 verisinde çalıştı. Çakışma ve ücret kontrolleri aykırı kayıt döndürmedi. |
| Teslim | Gereksinim kimlikleri 32/32 eşleşti. İzlenen 77 dosyada yerel parola ve yaygın gizli anahtar kalıpları tarandı. Eşleşme bulunmadı. `.env`, `.venv`, önbellekler ve ekran görüntüleri Git kapsamı dışında. |

## Çalıştırma ve kalan kabul adımları

Hazır iş istasyonunda proje kökünden PowerShell ile çalıştırın.

```powershell
.\.venv\Scripts\python.exe -m app
```

İsteğe bağlı örnek veri için `.\.venv\Scripts\python.exe -m scripts.load_demo --target dev --apply` komutu uygulama yöneticisiyle çalıştırılır. İlk yükleme kalıcıdır. Tekrar çalıştırmak tarihleri yenilemez. Bu fazda geliştirme verileri ve hesapları değiştirilmedi.

- Sunum bilgisayarında ölçekleme, klavye erişimi, iki rolle oturum açma ve uçtan uca teslim–iade–tahsilat akışını elle doğrulayın. Ekip üyeleri katkılarını ayrıca teyit etmelidir.
- Yerel veritabanı sahibi doğrudan SQL ile uygulama izinlerini aşabilir. Sistem güvenilir eğitim ortamıyla sınırlıdır. Ödemeler kaydedilir, banka işlemi yapılmaz. Bağlantı kesilirse aynı pencereden tekrar deneyin veya ödeme geçmişini kontrol edin.
- Bekleyen ekranlarda **Refresh** kullanın. Gecikmeden etkilenen rezervasyonlar personel onayı gerektirir. Yükseltme gösterimi için mevcut sütunu silmeden test komutlarını kullanın.
