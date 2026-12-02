# Dermatoloji Randevu Takipçisi (Akdeniz Üniv. Hastanesi)

**Dermatoloji Polikliniği 1** ve **3**'te boş randevu açıldığında (yeni slot ya da iptal) telefonuna
**ntfy** ile anında bildirim gönderir. Randevuyu senin yerine **almaz**; bildirime dokunup siteden kendin alırsın.

## 1. Telefonu hazırla (1 dk)
1. **ntfy** uygulamasını kur: [Android](https://play.google.com/store/apps/details?id=io.heckel.ntfy) / [iOS](https://apps.apple.com/app/ntfy/id1625396347)
2. `+` → **Subscribe to topic** → `config.env` içindeki `NTFY_TOPIC` değerini yaz.
3. Topic adını kimseyle paylaşma (bilen herkes bildirimleri görebilir).
4. Android'de: ntfy için pil optimizasyonunu kapat, bildirim önceliği "urgent" olanları sessiz modda bile göstermesine izin ver.

## 2. GitHub Actions ile 7/24 Ücretsiz Çalıştır (Önerilen)

GitHub Actions zamanlayıcısının izin verdiği en sık cron aralığı **5 dakikadır** (`*/5 * * * *`).
Bu projedeki iş akışı (`.github/workflows/monitor.yml`), her 5 dakikalık tetiklemede **55 saniye arayla 4 tur** kontrol yapar; böylece pratikte **yaklaşık dakikada bir** tarama yapılır.

> **Önemli (Dakika Kotası):**
> - Depoyu **Public (Herkese Açık)** açarsan GitHub Actions dakikaları **sınırsız ve tamamen ücretsizdir**. Kişisel hiçbir veri repoda yer almaz; `config.env` `.gitignore` içindedir ve `NTFY_TOPIC` değeri GitHub Secrets içinde şifreli tutulur.
> - Depoyu **Private (Gizli)** açarsan ücretsiz planda aylık 2.000 dakika kotası vardır (sürekli taramada ~2–7 günde dolar; GitHub Student/Pro hesabında 3.000 dk). Private kullanacaksan repo değişkenlerinden (`Variables`) `CI_CYCLES=1` yapabilirsin.

### Kurulum Adımları
1. GitHub'da yeni ve boş bir depo oluştur (ör. `akdeniz-randevu-takip`, sınırsız dakika için **Public**).
2. Bu klasörde terminali açıp kodu gönder:
   ```powershell
   git remote add origin https://github.com/KULLANICI_ADIN/akdeniz-randevu-takip.git
   git push -u origin main
   ```
3. GitHub deponda **Settings → Secrets and variables → Actions → New repository secret** yoluna git:
   - **Name:** `NTFY_TOPIC`
   - **Secret:** `config.env` dosyasındaki topic adın
4. **Actions** sekmesine gir → sol menüden **Randevu Takip**'i seç → sağdan **Run workflow → Run workflow** butonuna bas.
   - ~20 saniye içinde yeşil onay göreceksin ve telefonuna **"GitHub Actions takipçisi aktif ✅"** bildirimi gelecek.
   - Eğer hastane sitesi GitHub'ın yurt dışı sunucu IP'sini engellerse iş akışı kırmızı uyarı verir ve telefonuna hata bildirimi düşer.
5. Randevunu aldıktan sonra **Actions → Randevu Takip → sağ üst `...` → Disable workflow** ile takibi tek tıkla durdurabilirsin.

## 3. Yerelde veya VPS'te Çalıştırma (Alternatif)

### Yerelde dene
```powershell
pip install -r requirements.txt
python monitor.py --test-notify   # telefona test bildirimi
python monitor.py --once          # bir kere kontrol et, sonucu yazdır
python monitor.py                 # bilgisayar açıkken sürekli takip
```

### VPS'e kur (Ubuntu/Debian)
```bash
scp monitor.py requirements.txt config.env install.sh randevu.service root@SUNUCU_IP:/root/randevu/
ssh root@SUNUCU_IP
cd /root/randevu && sudo bash install.sh
journalctl -u randevu -f
```

## Ayarlar (`config.env` / GitHub Variables)
| Ayar | Varsayılan | Açıklama |
|---|---|---|
| `NTFY_TOPIC` | – | Telefonda abone olunan topic (GitHub'da **Secret** olarak eklenir) |
| `INTERVAL` | 60 | Yerel/VPS kontrol aralığı (sn), en az 30 |
| `CI_CYCLES` | 4 | GitHub Actions'ta her 5 dk tetiklemesinde kaç tur kontrol yapılacağı |
| `CI_INTERVAL` | 55 | GitHub Actions turları arası bekleme (sn), en az 30 |
| `WEEKS` | 6 | Kaç hafta ileriye bakılacak |
| `RANDEVU_TIPI` | 1 | 1 = Normal (08-17), 2 = Muayene (16-19) |
| `HEARTBEAT_HOURS` | 24 | "Çalışıyorum" bildirimi aralığı (0 = kapalı) |

## Bildirimler
- 🚨 **Boş randevu** (`urgent`): poliklinik, tarih ve saat. Aynı slot için tekrar bildirim gelmez; slot dolup yeniden boşalırsa tekrar gelir.
- ⚠️ Art arda hata olursa uyarı, düzelince bilgi gelir.
- 💓 Günde 1 "çalışıyorum" bildirimi.

## Randevuyu alırken
Bildirim gelince hemen: siteye gir → Normal Randevu → Dermatoloji → Poliklinik 1/3 → takvimdeki açık slot →
T.C. kimlik + doğrulama (reCAPTCHA). İptal edilen slotlar hızlı kapılır.
