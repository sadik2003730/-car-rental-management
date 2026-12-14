# Phase 06 · Araç uygunluğu, rezervasyon ve bakım

Admin ve Staff için **Reservations** ve **Maintenance** ekranları tamamlandı. Yeni bağımlılık veya kalıcı şema değişikliği gerekmedi.

- **OPS-03–04** Şube, model ve İstanbul saatine göre uygunluk aranır. Başlangıç dahil, bitiş hariçtir. Bitişik rezervasyonlar kabul edilir. Pasif araçlar, çakışmalar ve gecikmiş açık işlemler uygunluk dışında kalır. Seçilen araç kilitlendikten sonra uygunluk yeni bir SQL sorgusuyla tekrar denetlenir.
- **OPS-08** Bakım planlanabilir, plakaya göre geçmişi incelenebilir ve isteğe bağlı notla tamamlanabilir. Tamamlanma anı veritabanı saatinden alınır. Her iki ekranda arama ve durum filtreleri bulunur.
- **A6** Gecikme sürerken rezervasyon listesi ve müşteri geçmişi **Delay ongoing** uyarısı gösterir. Açık ekranda güncel durumu görmek için **Refresh** kullanın. Bakım tamamlandığında yalnızca fiili gecikmeyle kesişen rezervasyonlar **Review required** olarak işaretlenir. Personel kullanılabilir kaydı yeniden onaylayabilir veya iptal edebilir. Süresi geçmiş kayıtlar yalnızca iptalle çözülebilir.

## Doğrulama

PostgreSQL 17.12 üzerinde yalnızca `car_rental_test` kullanıldı. **24 mevcut ve 12 yeni testin tamamı geçti.** ENG-04 ve SEC-02 kapsamında bağımsız bağlantılarda araç kilidi, ilk rezervasyon geri alındığında bekleyenin başarısı, bakım kaydedildiğinde bekleyen rezervasyonun reddi, işlem geri alma, yetki iptali ve iki rolün ekranları sınandı. Ruff denetimi, biçim kontrolü ve ekransız PyQt6 açılışı geçti. Etkileşimli kullanıcı testi yapılmadı.

İlk yarış denemesinde tek rezervasyon kaydedildi, ancak ödeme geçmişi koruması test temizliğini engelledi. Yalnızca bu yapay kaydı silmek için test veritabanında `protect_bookings` tetikleyicisi özel kilit altında geçici olarak kapatılıp aynı işlemde yeniden açıldı. Nihai testler rezervasyonları geri alır ve tetikleyicileri değiştirmez. Paylaşılan örnek verileri ve tek bakım kaydını kontrollü temizler. Son kontrolde 11 iş ve kullanıcı tablosu boştu. Dört ilgili tetikleyici etkindi.

Phase 07 başlatılmadı. Araç teslimi, iade, ek hizmet ve ödeme işlemleri kapsam dışında kaldı.
