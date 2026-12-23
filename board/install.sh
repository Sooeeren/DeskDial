#!/bin/bash
# Sets the display up on a Radxa Cubie A5E running Radxa's Debian image.
#   sudo ./install.sh            install, then reboot
#   sudo ./install.sh uninstall  put everything back, then reboot
#
# It installs numpy and Pillow into lib/ next to this script, turns on hardware SPI1
# with Radxa's own overlay, and adds a service that starts the player at every boot.
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "Please run with sudo."; exit 1; }
DIR="$(dirname "$(readlink -f "$0")")"
WHO="${SUDO_USER:-}"
OVERLAY=/boot/dtbo/sun55iw3p1-spi1-spidev.dtbo
BOOT=/boot/extlinux/extlinux.conf
UNIT=/etc/systemd/system/deskdial.service

if [ "${1:-}" = uninstall ]; then
  systemctl disable --now deskdial.service || true
  rm -f "$UNIT"; systemctl daemon-reload
  if [ -e "$OVERLAY" ]; then mv "$OVERLAY" "$OVERLAY.disabled"; u-boot-update; fi
  echo "Removed. Reboot to finish: sudo reboot"; exit 0
fi

[ -n "$WHO" ] && [ "$WHO" != root ] || { echo "Please run it with sudo from the user that should run the display."; exit 1; }
[ -e "$OVERLAY" ] || [ -e "$OVERLAY.disabled" ] || { echo "SPI1 overlay not found. Is this a Cubie A5E with Radxa's image? Nothing changed."; exit 1; }
python3 -m pip --version >/dev/null 2>&1 || { echo "pip is missing, install it first: sudo apt install python3-pip"; exit 1; }

sudo -u "$WHO" python3 -m pip install --only-binary=:all: --upgrade --target "$DIR/lib" -r "$DIR/requirements.txt"

[ -e "$BOOT.before-deskdial" ] || cp "$BOOT" "$BOOT.before-deskdial"
if [ -e "$OVERLAY.disabled" ]; then mv "$OVERLAY.disabled" "$OVERLAY"; fi
u-boot-update
if ! grep -q "fdtoverlays.*spi1-spidev" "$BOOT"; then
  echo "The boot config did not pick up the overlay, undoing."
  mv "$OVERLAY" "$OVERLAY.disabled"; cp "$BOOT.before-deskdial" "$BOOT"; exit 1
fi

if [ -e /etc/systemd/system/round-display.service ]; then  # DeskDial's old name
  systemctl disable --now round-display.service || true
  rm -f /etc/systemd/system/round-display.service
fi
sed -e "s|@USER@|$WHO|g" -e "s|@DIR@|$DIR|g" "$DIR/deskdial.service" > "$UNIT"
systemctl daemon-reload
systemctl enable deskdial.service
echo; echo "All set. After the reboot the control page is at http://$(hostname -I | cut -d' ' -f1):8080"
echo "Rebooting in 5 seconds, Ctrl+C to do it later."; sleep 5; systemctl reboot
