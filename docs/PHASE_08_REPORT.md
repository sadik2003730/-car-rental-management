# Phase 08 · Raporlama, örnek veriler ve bütünleştirme

**Dashboard ve Reports (REP-01–05).** Ana ekran filo, anlık uygunluk, açık kiralamalar, yaklaşan rezervasyonlar, gecikmeler, bekleyen tahsilat, aylık gelir ve bakımdaki araçları gösterir. Beş raporun tümünde ilk teslim şubesi ve İstanbul saatine göre ay aralığı seçilebilir. Gelir ödeme ayına, model ve şube hareketleri teslim ayına, gecikmeler vade ayına, bakiye iade ayına göre filtrelenir. Gelir, model ve şube raporlarında karşılaştırma çubukları bulunur.

**Şema yükseltmesi (DDL-02, AR-001).** Önce test veritabanında mevcut kiralamalar, beş görünüm, Staff reddi, tekrar çalıştırma ve denetim kaydı hatasında geri alma sınandı. Ardından yerel Admin oturumuyla `car_rental_dev` sürüm 2'ye yükseltildi. Tek bir başarılı yükseltme kaydı ve aynı kullanıcıya ait denetim olayı doğrulandı. `rentals.internal_notes` isteğe bağlıdır. **Rental details** ekranında açık kiralamalarda düzenlenir, iade sonrasında salt okunurdur.

**Örnek veriler (QA-01).** Faker 454 tohumu ile 4 şube, 15 model, 60 araç, 100 müşteri, 150 rezervasyon, 80 kiralama, 8 ek hizmet, 80 hizmet satırı, 70 ödeme ve 16 bakım kaydı üretildi. Testte 12 açık kiralama, 4 gecikme ve 19 ödenmemiş veya kısmen ödenmiş bakiye doğrulandı. İlk yükleme tarihleri belirler. Tekrar çalıştırma verileri çoğaltmaz. Çakışma tüm yüklemeyi geri alır.

Geliştirme veritabanına örnek veri otomatik yüklenmedi. Proje kökünde ilk komutu isteğe bağlı olarak çalıştırıp uygulama Admin hesabıyla giriş yapın. İkinci komut masaüstünü açar.

```powershell
.\.venv\Scripts\python.exe -m scripts.load_demo --target dev --apply
.\.venv\Scripts\python.exe -m app
```

**Doğrulama.** Yalnızca `car_rental_test` üzerinde 54 mevcut ve 8 yeni testin tamamı geçti. Raporlar bağımsız SQL toplamlarıyla karşılaştırıldı. İki rolün gezinmesi, ekransız PyQt6 açılışı ve Ruff kontrolleri geçti. Test şeması v1 olarak korundu. 11 tablo boş, 17 tetikleyici etkin kaldı. Geçici yarış şeması kalmadı. Yeni bağımlılık gerekmedi.

Phase 09 başlatılmadı. Kapsamlı kabul testi, son görsel düzenlemeler ve teslim hazırlığı sonraki aşamaya ayrıldı.
