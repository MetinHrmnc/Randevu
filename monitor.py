#!/usr/bin/env python3
"""Akdeniz Üniv. Hastanesi - Dermatoloji Poliklinik 1 & 3 boş randevu takipçisi.

Sadece takip eder ve ntfy ile telefona bildirim yollar. Randevu ALMAZ.
Ayarlar ortam değişkenlerinden veya config.env dosyasından okunur.
"""
import json
import logging
import os
import random
import re
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

BASE = "https://hastanelab.akdeniz.edu.tr/MiaMedRandevu"
BOOK_URL = BASE + "/"
DERMATOLOJI_ID = 275
POLIKLINIKLER = {20568: "Dermatoloji Pol. 1", 1070: "Dermatoloji Pol. 3"}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

HERE = Path(__file__).resolve().parent
log = logging.getLogger("randevu")


# ---------------------------------------------------------------- config
def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


load_env_file(HERE / "config.env")

NTFY_SERVER = os.getenv("NTFY_SERVER", "https://ntfy.sh").rstrip("/")
NTFY_TOPIC = os.getenv("NTFY_TOPIC", "")
NTFY_TOKEN = os.getenv("NTFY_TOKEN", "")
INTERVAL = max(30, int(os.getenv("INTERVAL", "60")))
CI_CYCLES = max(1, int(os.getenv("CI_CYCLES", "4")))
CI_INTERVAL = max(30, int(os.getenv("CI_INTERVAL", "50")))
WEEKS = max(1, int(os.getenv("WEEKS", "6")))
RANDEVU_TIPI = int(os.getenv("RANDEVU_TIPI", "1"))  # 1 normal, 2 muayene
HEARTBEAT_HOURS = float(os.getenv("HEARTBEAT_HOURS", "24"))
STATE_FILE = Path(os.getenv("STATE_FILE", str(HERE / "state.json")))


# ---------------------------------------------------------------- notify
def notify(title: str, message: str, priority: str = "default",
           tags: str = "", click: str = "") -> bool:
    if not NTFY_TOPIC:
        log.warning("NTFY_TOPIC yok, bildirim atlanıyor: %s | %s", title, message)
        return False
    headers = {"Title": title.encode("utf-8"), "Priority": priority}
    if tags:
        headers["Tags"] = tags
    if click:
        headers["Click"] = click
    if NTFY_TOKEN:
        headers["Authorization"] = "Bearer " + NTFY_TOKEN
    try:
        r = requests.post(f"{NTFY_SERVER}/{NTFY_TOPIC}",
                          data=message.encode("utf-8"), headers=headers, timeout=15)
        r.raise_for_status()
        return True
    except Exception as e:  # noqa: BLE001
        msg = str(e).replace(NTFY_TOPIC, "***") if NTFY_TOPIC else str(e)
        log.error("Bildirim gönderilemedi: %s", msg)
        return False


# ---------------------------------------------------------------- scraping
TOKEN_RE = re.compile(r'id="forgeryTokenShared"\s+value="([^"]+)"')
DATE_RE = re.compile(r"(\d\d\.\d\d\.\d{4})<br>([^<]*)")
CELL_RE = re.compile(r"<td\b[^>]*vertical-align:top[^>]*>(.*?)</table>\s*</td>", re.S)
SLOT_RE = re.compile(r"<a\b([^>]*)>(.*?)</a>", re.S)
TIME_RE = re.compile(r"\d{1,2}:\d{2}(?:\s*-\s*\d{1,2}:\d{2})?")


def token(html: str) -> str:
    m = TOKEN_RE.search(html)
    if not m:
        raise RuntimeError("forgery token bulunamadı (site yapısı değişmiş olabilir)")
    return m.group(1)


def parse_week(thead: str, tbody: str) -> tuple[list[tuple[str, str]], int]:
    """(boş slotlar [(tarih, saat)], toplam slot sayısı) döner."""
    dates = [f"{d} {g.strip()}" for d, g in DATE_RE.findall(thead or "")]
    cells = CELL_RE.findall(tbody or "")
    free, total = [], 0
    for i, cell in enumerate(cells):
        day = dates[i] if i < len(dates) else f"gün#{i}"
        for attrs, inner in SLOT_RE.findall(cell):
            total += 1
            full = "disabled" in attrs or "fa-ban" in inner
            if not full or "Step04Operation(" in attrs:
                tm = TIME_RE.search(re.sub(r"<[^>]+>", " ", inner))
                free.append((day, tm.group(0) if tm else re.sub(r"<[^>]+>", "", inner).strip()))
    return free, total


def check_poliklinik(birim_id: int, dept_id: int = DERMATOLOJI_ID,
                     weeks: int = WEEKS) -> tuple[list[tuple[str, str]], int]:
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "X-Requested-With": "XMLHttpRequest",
                      "Accept-Language": "tr-TR,tr;q=0.9"})

    def post(path, body, html):
        r = s.post(BASE + path, json=body, headers={"VerificationToken": token(html)}, timeout=25)
        r.raise_for_status()
        j = r.json()
        if not j.get("IsStatus"):
            raise RuntimeError(f"{path} başarısız: {str(j)[:200]}")
        return j

    def get(path):
        r = s.get(BASE + path, timeout=25)
        r.raise_for_status()
        return r.text

    post("/Step01/Operation", {"param": RANDEVU_TIPI}, get("/"))
    post("/Step02/Operation", {"param": dept_id}, get("/2"))
    post("/Step03/Operation", {"BirimID": birim_id, "PersonelID": 0}, get("/3"))
    h4 = get("/4")
    free, total = [], 0
    for w in range(weeks):
        j = post("/Step04/OperationWeek", {"WeekNumber": w}, h4)
        f, t = parse_week(j.get("IsData", ""), j.get("IsTbodyData", ""))
        free += f
        total += t
        time.sleep(0.3)
    return free, total


# ---------------------------------------------------------------- state
def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {"free": [], "last_heartbeat": 0, "errors": 0}


def save_state(st: dict) -> None:
    STATE_FILE.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main loop
def run_once(st: dict) -> None:
    current: list[str] = []
    summary = []
    for bid, name in POLIKLINIKLER.items():
        free, total = check_poliklinik(bid)
        summary.append(f"{name}: {len(free)}/{total} boş")
        current += [f"{name} | {d} | {t}" for d, t in free]
    log.info("Kontrol: %s", " ; ".join(summary))

    prev = set(st.get("free", []))
    new = [x for x in dict.fromkeys(current) if x not in prev]
    if new:
        body = "\n".join(new[:20]) + (f"\n... +{len(new) - 20} daha" if len(new) > 20 else "")
        log.warning("YENİ BOŞ RANDEVU:\n%s", body)
        notify(f"Dermatoloji: {len(new)} boş randevu!", body + "\n\nHemen al: " + BOOK_URL,
               priority="urgent", tags="rotating_light,hospital", click=BOOK_URL)
    st["free"] = sorted(set(current))


def run_ci() -> int:
    """GitHub Actions / cron için çoklu kontrol modu."""
    if not NTFY_TOPIC and "--allow-no-topic" not in sys.argv:
        log.error("NTFY_TOPIC tanımlı değil! GitHub Secrets içine NTFY_TOPIC ekleyin.")
        return 1

    st = load_state()
    before = json.dumps(st, sort_keys=True)
    had_success = False
    log.info("CI kontrolü başladı: tur=%s, aralık=%ss, hafta=%s, tip=%s, topic=%s",
             CI_CYCLES, CI_INTERVAL, WEEKS, RANDEVU_TIPI, "ayarlı" if NTFY_TOPIC else "YOK")

    for i in range(CI_CYCLES):
        try:
            log.info("--- Tur %d/%d ---", i + 1, CI_CYCLES)
            run_once(st)
            had_success = True
            if st.get("errors", 0) >= 3:
                notify("Takipçi tekrar çalışıyor", "Hastane sitesine erişim düzeldi.", priority="low")
            st["errors"] = 0

            now = int(time.time())
            last_hb = st.get("last_heartbeat", 0)
            if last_hb == 0:
                notify(
                    "GitHub Actions takipçisi aktif ✅",
                    f"Pol. 1 ve 3 izleniyor ({WEEKS} hafta). Şu an boş: {len(st['free'])}.",
                    priority="default",
                    tags="white_check_mark",
                )
                st["last_heartbeat"] = now
            elif HEARTBEAT_HOURS > 0 and now - last_hb > HEARTBEAT_HOURS * 3600:
                notify(
                    "Takipçi çalışıyor",
                    f"Şu an boş: {len(st['free'])}. {datetime.now():%d.%m %H:%M}",
                    priority="min",
                    tags="heartbeat",
                )
                st["last_heartbeat"] = now
        except Exception as e:  # noqa: BLE001
            st["errors"] = st.get("errors", 0) + 1
            log.error("Tur %d hata (toplam ardışık=%d): %s", i + 1, st["errors"], e)
            if st.get("last_heartbeat", 0) == 0 and st["errors"] == 1:
                notify(
                    "GitHub Actions siteye erişemedi!",
                    f"Hastane sitesi yanıt vermedi veya IP engelledi: {e}",
                    priority="high",
                    tags="warning",
                )
                save_state(st)
                return 1
            if st["errors"] == 3:
                notify("Takipçi hata veriyor", f"Art arda 3 hata: {e}", priority="high", tags="warning")

        if json.dumps(st, sort_keys=True) != before:
            save_state(st)
            before = json.dumps(st, sort_keys=True)

        if i < CI_CYCLES - 1:
            time.sleep(CI_INTERVAL + random.uniform(0, 5))

    return 0 if had_success else 1


def run_live_slot_test() -> int:
    """Hastanedeki gerçek açık bir poliklinik (Aile Hekimliği) üzerinden uçtan uca ayrıştırıcı + bildirim testi."""
    free, total = check_poliklinik(birim_id=280, dept_id=208, weeks=2)
    uniq = list(dict.fromkeys(f"Aile Hekimliği (TEST) | {d} | {t}" for d, t in free))
    log.info("Canlı test (Aile Hekimliği): %d/%d boş slot (%d saat dilimi)", len(free), total, len(uniq))
    if not uniq:
        log.warning("Aile Hekimliği'nde ilk 2 haftada boş slot bulunamadı.")
        return 1
    body = "\n".join(uniq[:8]) + (f"\n... +{len(uniq) - 8} saat dilimi daha" if len(uniq) > 8 else "")
    ok = notify(
        f"[TEST] Gerçek Boş Slot Doğrulandı ({len(uniq)} saat)",
        body + "\n\n(Aile Hekimliği üzerinden canlı ayrıştırıcı testi başarılı ✅)",
        priority="urgent",
        tags="white_check_mark,hospital",
        click=BOOK_URL,
    )
    return 0 if ok else 1


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        stream=sys.stdout)
    if "--test-notify" in sys.argv:
        ok = notify("Randevu takipçisi test", "Bildirimler çalışıyor ✅", tags="white_check_mark")
        print("Gönderildi" if ok else "Gönderilemedi")
        sys.exit(0 if ok else 1)
    if "--live-slot-test" in sys.argv:
        sys.exit(run_live_slot_test())
    if "--ci" in sys.argv:
        sys.exit(run_ci())
    if "--once" in sys.argv:
        for bid, name in POLIKLINIKLER.items():
            free, total = check_poliklinik(bid)
            print(f"{name}: {len(free)} boş / {total} slot")
            for d, t in free:
                print("   ", d, t)
        return

    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    st = load_state()
    log.info("Başladı: aralık=%ss, hafta=%s, tip=%s, topic=%s", INTERVAL, WEEKS, RANDEVU_TIPI,
             "ayarlı" if NTFY_TOPIC else "YOK")
    notify("Randevu takipçisi başladı", f"Pol. 1 ve 3, {WEEKS} hafta, {INTERVAL} sn aralıkla izleniyor.",
           priority="low", tags="eyes")
    errors = 0
    while True:
        try:
            run_once(st)
            if errors >= 5:
                notify("Takipçi tekrar çalışıyor", "Siteye erişim düzeldi.", priority="low")
            errors = 0
            if HEARTBEAT_HOURS > 0 and time.time() - st.get("last_heartbeat", 0) > HEARTBEAT_HOURS * 3600:
                if st.get("last_heartbeat"):
                    notify("Takipçi çalışıyor", f"Şu an boş: {len(st['free'])}. "
                           f"{datetime.now():%d.%m %H:%M}", priority="min", tags="heartbeat")
                st["last_heartbeat"] = time.time()
            save_state(st)
            delay = INTERVAL + random.uniform(0, 10)
        except Exception as e:  # noqa: BLE001
            errors += 1
            log.error("Hata (%d): %s", errors, e)
            if errors == 5:
                notify("Takipçi hata veriyor", f"Art arda 5 hata: {e}", priority="high", tags="warning")
            delay = min(INTERVAL * (2 ** min(errors, 4)), 900)
        time.sleep(delay)


if __name__ == "__main__":
    main()
