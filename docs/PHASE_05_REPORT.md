# Phase 05 · Filo ve müşteri yönetimi

**Tamamlandı.** OPS-01 ve OPS-02 kapsamında Admin ve Staff için mevcut PyQt6 menüsüne iki çalışma alanı eklendi.

- **Fleet** altında Branches, Models ve Vehicles sekmeleri bulunuyor. Önce şube ve model ekleyin, ardından araç kaydedin. Günlük TRY tarifeleri Decimal ve ROUND_HALF_UP ile iki basamağa yuvarlanır. Araçlar şube ve aktiflik durumuna göre filtrelenebilir.
- **Customers** ekranında iletişim ve ehliyet bilgileri düzenlenebilir. Süresi geçen ehliyetler kayıtta tutulur ve ayrı filtrelenir. Seçili müşteri için **View history** rezervasyonları ve kiralamaları salt okunur sekmelerde gösterir.
- Tüm listeler arama, filtreleme, ekleme, düzenleme ve onaylı silmeyi destekler. Bağlı kayıtlar silinemez. Geçmişi bulunan aracı **Edit** üzerinden pasifleştirin. Açık rezervasyon, kiralama veya tamamlanmamış bakım varken şube değişimi ve pasifleştirme engellenir. Kilometre düşürülemez. Eşzamanlı değişikliklerde eski formun güncel kaydı ezmesi önlenir.

## Doğrulama

11 yeni ve 13 mevcut testin **24'ü de geçti**. Yalnızca `car_rental_test` kullanıldı. CRUD, geçersiz girdiler, tekrarlanan tanımlayıcılar, ilişkisel silme kısıtları, geçmiş, yetki iptali ve her iki rolün ekranları sınandı. Testlerden sonra kontrol edilen dokuz tabloda örnek kayıt kalmadı. Ruff ve ekransız PyQt6 açılış kontrolü geçti.

Şema değişikliği veya ek bağımlılık gerekmedi. Uygulamayı PowerShell üzerinden `.\.venv\Scripts\python.exe -m app` komutuyla başlatabilirsiniz. Rezervasyon, bakım, kiralama ve ödeme işlemleri bu aşamada uygulanmadı. Phase 06 başlatılmadı.
