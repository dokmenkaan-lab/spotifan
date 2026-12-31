# SpotiFan

Gerçek Windows laptop fanları ile Spotify şarkılarını çalan sade masaüstü uygulaması.  
Web sitesi veya sanal fan simülatörü içermez; doğrudan bilgisayarınızın gerçek fan donanımını (EC / GPU) kontrol eder.

## Gerçek Laptop Fan Kontrolü Nasıl Çalışır?

Laptoplarda fanlar masaüstü anakartlarından farklı olarak **Embedded Controller (EC)** ve harici GPU sürücüleri üzerinden yönetilir. SpotiFan iki gerçek donanım kaynağını birlikte tarar:

1. **NoteBook FanControl (NBFC / `nbfc.exe`):** ASUS, Lenovo, HP, Acer, Dell, MSI, Monster/Clevo, Casper vb. yüzlerce laptopun gerçek EC fanlarını doğrudan kontrol eder.
2. **LibreHardwareMonitor (`LibreHardwareMonitorLib.dll`):** Desteklenen laptop GPU fanlarını, EC/SuperIO fanlarını ve CPU/GPU sıcaklık sensörlerini okur/yönetir.

Her ikisi de aynı anda çalışabilir (ör. CPU fanı NBFC üzerinden, GPU fanı LHM üzerinden). Kontrol edilebilir gerçek bir fan bulunmazsa uygulama sahte/sanal fan uydurmaz; bilgisayar modelinizi ve eksik sürücü/yetki durumunu açıkça listeler.

## Ses ve Nota Eşleme

- **WASAPI Loopback (`pyaudiowpatch`):** Spotify API anahtarı veya sanal ses kablosu gerekmeden hoparlöre giden Spotify sesini yakalar.
- **YIN Pitch + FFT Enerji Analizi:** Çalan şarkının notasını ve Bas / Orta / Tiz enerjilerini çıkarıp laptop fanının gerçek devir aralığına (`1800–5200 RPM` veya kalibrasyon eğrinize) eşler.
- **Modlar:** `Melodi` (canlı Spotify notası), `Ritim` (bas vuruşları), `Coklu` (CPU/GPU fanlarına ayrı roller), `Test` (Imperial March, Mario, Nokia, Do-Re-Mi).
- **Termal Koruma:** Laptop sıcaklıklarına uygun olarak varsayılan sınır `85°C` (`92°C` acil soğutma). Limit aşılırsa fanlar anında `%100` soğutmaya alınır; uygulama kapanınca tüm fanlar otomatik EC/BIOS kontrolüne döndürülür.

## Windows Kurulumu

### Hazır `.exe` İndirme (Önerilen)
1. [GitHub Releases](https://github.com/dokmenkaan-lab/spotifan/releases/latest) sayfasından **`SpotiFan.exe`** dosyasını indirin.
2. Çift tıklayıp açın (gerçek fan kontrolü için otomatik olarak Yönetici / UAC izni ister; `LibreHardwareMonitorLib.dll` içine gömülüdür).
3. Laptopunuzun CPU fanı sadece LHM ile görünmüyorsa **NoteBook FanControl (NBFC)** kurup model profilinizi seçin (`nbfc config --recommend` -> `nbfc config --apply "<profil>"`), ardından SpotiFan içinden **Tekrar Tara** butonuna basın.

### Kaynak Koddan Çalıştırma veya Kendi `.exe`'nizi Derleme
```bat
git clone https://github.com/dokmenkaan-lab/spotifan.git
cd spotifan
```
- Doğrudan çalıştırmak için: `run_windows.bat` -> Sağ tık -> **Yönetici olarak çalıştır**
- Kendi `dist\SpotiFan.exe` dosyanızı derlemek için: `build_exe.bat`

## Testler

```bash
pip install -e ".[dev]"
pytest -v
```

## Lisans

MIT
