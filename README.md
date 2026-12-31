# SpotiFan

**Bilgisayarınızın fanları ile Spotify şarkılarını çalan yerel Windows masaüstü uygulaması.**  
*(Web sitesi değildir — Python + CustomTkinter ile geliştirilmiş saf masaüstü pencere uygulamasıdır.)*

## Nasıl Çalışır?

Bir bilgisayar fanının çıkardığı temel akustik frekans (kanat geçiş frekansı), fanın devir hızına (RPM) ve kanat sayısına bağlıdır:

$$f_{\text{kanat}} = \frac{\text{RPM} \times N_{\text{kanat}}}{60}$$

**SpotiFan**, bilgisayarınızda Spotify çalarken:

1. **Canlı Ses Yakalama (WASAPI Loopback):** Hiçbir Spotify API anahtarı veya sanal ses kablosu gerektirmeden doğrudan hoparlöre giden Spotify sesini yakalar.
2. **Gerçek Zamanlı Müzik Analizi (DSP):** YIN temel frekans (pitch) algoritması ile melodinin notasını (`A4`, `C#5` vb.) ve FFT ile **Bas / Orta / Tiz** enerjilerini + ritim vuruşlarını çıkarır.
3. **Oktav Katlamalı RPM/PWM Eşleme:** Algılanan notayı fanın fiziksel devir aralığına (ör. 800–2500 RPM) oktav katlayarak indirger ve fan kalibrasyon eğrisine göre PWM (%) sinyali üretir.
4. **Donanım Fan Kontrolü (Windows):** `LibreHardwareMonitorLib.dll` üzerinden anakart (SuperIO) ve GPU fanlarını yönetir. Yonetici yetkisi yoksa veya test etmek isterseniz **Simülasyon Modu** + **Fan Sesi Önizleme** ile güvenle deneyebilirsiniz.
5. **Termal Güvenlik Koruyucusu:** CPU ve GPU sıcaklıklarını anlık izler. Belirlenen sınır (varsayılan `80°C`) aşılırsa müzik modülasyonunu anında kesip fanları `%100` soğutmaya alır. Uygulama kapandığında tüm fanlar otomatik olarak BIOS/donanım kontrolüne geri döndürülür.

---

## Özellikler

- **4 Farklı Çalma Modu:**
  - **Melodi (Spotify):** Canlı Spotify şarkısının notasını fan devrine dönüştürür.
  - **Ritim / Bas:** Bas vuruşlarına göre fan hızını ritmik olarak dalgalandırır.
  - **Çoklu Fan Armoni:** Her fana ayrı rol atayabilirsiniz (`Melodi`, `Bas`, `Tiz`).
  - **Test Melodisi:** Spotify açmadan hemen fanlarınızı test edin (*Imperial March*, *Super Mario Bros*, *Nokia*, *Do-Re-Mi Gam*).
- **Sıfır Kurulum Spotify Entegrasyonu:** Windows'taki Spotify masaüstü uygulamasından çalan şarkı adını otomatik okur; `⏮ / ⏯ / ⏭` medya tuşlarıyla kontrol eder. (İsteğe bağlı olarak `.env` ile Spotify Web API de desteklenir.)
- **Otomatik Fan Kalibrasyonu:** `%30 -> %100` PWM taraması yaparak her fanın gerçek RPM eğrisini ölçer ve kaydeder.
- **Acil Durum Butonu:** Tek tıkla tüm fanları anında otomatik moda döndürür.

---

## Windows Kurulumu ve Çalıştırma

### Gereksinimler
- Windows 10 / 11
- Python 3.10 veya üzeri

### Hızlı Başlatma (Tek Tık)
1. Depoyu indirin veya klonlayın:
   ```bat
   git clone https://github.com/dokmenkaan-lab/spotifan.git
   cd spotifan
   ```
2. **`run_windows.bat`** dosyasına sağ tıklayıp **"Yönetici olarak çalıştır"** (*Run as Administrator*) deyin.
   - Script otomatik olarak sanal ortam (`.venv`) oluşturur, bağımlılıkları kurar, resmi `LibreHardwareMonitorLib.dll` dosyasını `libs/` klasörüne indirir ve uygulamayı açar.
   - Yönetici olarak çalıştırmazsanız uygulama güvenli **Simülasyon Modu** ile açılır.

### Manuel Kurulum
```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python scripts\download_lhm.py
python -m spotifan
```

---

## İsteğe Bağlı: Spotify Web API

SpotiFan, Windows'ta Spotify masaüstü uygulaması ile **hiçbir API anahtarı olmadan** çalışır.  
İsterseniz daha zengin oynatma kontrolü için `.env.example` dosyasını `.env` olarak kopyalayıp Spotify Developer bilgilerinizi ekleyebilirsiniz:

```env
SPOTIFY_CLIENT_ID=your_client_id
SPOTIFY_CLIENT_SECRET=your_client_secret
SPOTIFY_REDIRECT_URI=http://127.0.0.1:8888/callback
```

---

## Önemli Donanım ve Güvenlik Notları

- **Laptop Fanları:** Bazı dizüstü bilgisayarların fanları üretici EC (Embedded Controller) tarafından kilitli olabilir; masaüstü anakart PWM fanlarında ve birçok ekran kartı fanında en iyi sonucu alırsınız.
- **Mekanik Aşınma:** Fan hızını çok uzun süre agresif şekilde değiştirmek fan rulmanlarını yorabilir. Eğlence/deney amaçlı kısa oturumlarda kullanmanız önerilir.
- **Sıcaklık Koruması:** Varsayılan maksimum güvenli sıcaklık `80°C` olarak ayarlıdır; arayüzden `65°C`–`90°C` arasında değiştirebilirsiniz.

---

## Geliştirme ve Testler

```bash
pip install -e ".[dev]"
pytest -v
```

## Lisans

MIT
