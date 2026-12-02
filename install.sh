#!/usr/bin/env bash
# Ubuntu/Debian VPS kurulumu: sudo bash install.sh
set -euo pipefail
APP_DIR=/opt/randevu
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

apt-get update -y
apt-get install -y python3 python3-venv tzdata
timedatectl set-timezone Europe/Istanbul || true

id -u randevu >/dev/null 2>&1 || useradd --system --home "$APP_DIR" --shell /usr/sbin/nologin randevu
mkdir -p "$APP_DIR"
cp "$SRC_DIR/monitor.py" "$SRC_DIR/requirements.txt" "$APP_DIR/"
[ -f "$APP_DIR/config.env" ] || cp "$SRC_DIR/config.env" "$APP_DIR/config.env"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"
chown -R randevu:randevu "$APP_DIR"
chmod 600 "$APP_DIR/config.env"

echo ">> Siteye erişim testi:"
sudo -u randevu "$APP_DIR/venv/bin/python" "$APP_DIR/monitor.py" --once

cp "$SRC_DIR/randevu.service" /etc/systemd/system/randevu.service
systemctl daemon-reload
systemctl enable --now randevu
systemctl --no-pager status randevu | head -n 15
echo ">> Kuruldu. Loglar: journalctl -u randevu -f"
