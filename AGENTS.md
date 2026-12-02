# AGENTS.md — Akdeniz Üniv. Hastanesi Dermatoloji Randevu Takipçisi

## Amaç
Akdeniz Üniversitesi Hastanesi online randevu sisteminde (MiaMedRandevu) **Dermatoloji Polikliniği 1** ve
**Dermatoloji Polikliniği 3** için boş randevu açıldığında (yeni slot / iptal) telefona **anında push bildirimi** göndermek.

> Script SADECE takip eder ve bildirir. Randevu almaz. 5. adım (onay) T.C. kimlik + reCAPTCHA gerektirir;
> reCAPTCHA otomatik geçilmeyecek — randevuyu kullanıcı kendisi alır.

## Site Keşif Bulguları (2026-12-02)
Base: `https://hastanelab.akdeniz.edu.tr/MiaMedRandevu`

Akış oturum (ASP.NET cookie) tabanlıdır; `/3` gibi adımlara doğrudan GET atılırsa **500** döner.
Her sayfada `<input id="forgeryTokenShared" value="...">` vardır, POST'larda `VerificationToken` header'ı olarak gönderilir.

| Adım | İstek | Gövde (JSON) | Not |
|---|---|---|---|
| 0 | `GET /` | – | token al |
| 1 | `POST /Step01/Operation` | `{"param": 1}` | 1 = Normal (08-17), 2 = Muayene (16-19) |
| 2 | `GET /2` → `POST /Step02/Operation` | `{"param": 275}` | **275 = Dermatoloji** |
| 3 | `GET /3` → `POST /Step03/Operation` | `{"BirimID": X, "PersonelID": 0}` | **20568 = Pol. 1**, **1070 = Pol. 3** |
| 4 | `GET /4` → `POST /Step04/OperationWeek` | `{"WeekNumber": n}` | n = 0 (bu hafta), 1, 2, ... |

`OperationWeek` yanıtı: `{"IsStatus": true, "IsData": "<thead html>", "IsTbodyData": "<tbody html>"}`

- Dolu slot: `<a class='btn ... disabled'><i class='fa fa-ban'></i> 08:30 - 09:30</a>`
- **Boş slot tespiti**: `fa-ban` / `disabled` içermeyen `<a>` veya `Step04Operation(` onclick'i.
- Diğer dermatoloji birimleri (241 genel, 21190 öğretim üyesi) kapsam dışı.

## Mimari
- `monitor.py` — Python 3.12, `requests`. Döngü:
  1. Her poliklinik için yeni oturum aç → adım 0-3.
  2. `WeekNumber = 0..N` (varsayılan 6 hafta) tara, boş slotları `(poliklinik, tarih, saat)` olarak çıkar.
  3. Önceki duruma göre **yeni** açılan slotlar varsa bildirim gönder (aynı slot için tekrar spam yok).
  4. `INTERVAL` saniye bekle (+ küçük rastgele jitter). Hatalarda üstel geri çekilme.
- Bildirim: ntfy (`monitor.py` içinde `notify()`), topic `config.env`'de.
- `config.env` — ayarlar (topic, aralık, hafta sayısı, randevu tipi). `config.env.example` şablon.
- Çalıştırma:
  - **Birincil (GitHub Actions):** `.github/workflows/monitor.yml` — `*/5 * * * *` (en sık cron) + her çalışmada `CI_CYCLES=4` tur (`--ci` modu, pratikte ~dakikada 1 kontrol). `NTFY_TOPIC` GitHub Secrets'ta tutulur, `state.json` yalnızca değiştiğinde (`[skip ci]`) depoya kaydedilir.
  - **Alternatif (VPS):** Ubuntu/Debian üzerinde systemd — `install.sh` + `randevu.service`.
- CLI: `--ci` (GitHub Actions çoklu tur), `--once` (tek kontrol), `--test-notify` (test bildirimi).
- `state.json` — son görülen boş slotlar.
- Heartbeat: günde 1 kez "çalışıyorum" bildirimi + art arda hata olursa uyarı.

## Kurallar
- Sunucuya nazik ol: varsayılan 60 sn aralık, alt sınır 30 sn.
- Kişisel veri (TC, doğum tarihi) scriptte tutulmaz/gönderilmez.
- CAPTCHA'ya dokunulmaz.

## Adımlar
- [x] Siteyi keşfet, uç noktaları ve ID'leri çıkar
- [x] Kullanıcı tercihleri: **ntfy**, **VPS**, **Normal randevu (1)**, **60 sn**
- [x] `monitor.py` yaz
- [x] Sahte "boş slot" HTML'i ile ayrıştırıcıyı test et (`research/test_parse.py`)
- [x] Canlı `--once` testi (2026-12-02: Pol.1 0/864, Pol.3 0/864 boş)
- [x] Test bildirimi gönder (ntfy OK)
- [x] VPS kurulum dosyaları (`install.sh`, `randevu.service`)
- [x] README: kurulum ve kullanım
- [x] GitHub Actions (`*/5 * * * *` + 4x tur `--ci`) iş akışı ve yerel Git deposu hazırlandı
- [ ] GitHub deposuna push, `NTFY_TOPIC` secret ekleme ve ilk `Run workflow` doğrulaması (kullanıcı adımı)
