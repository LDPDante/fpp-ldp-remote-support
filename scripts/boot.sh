#!/bin/bash
# FPP "boot" hook: fppinit runs this early in every boot, right after cape
# detection and before it signals the OLED that detection is done.
#
# Puts the L Designs Plus logo on the PiCap OLED boot screen. FPP draws the
# cape's own logo there, which cape detection copies out of the cape EEPROM to
# /home/fpp/media/tmp/cape-image.xbm (cached in /var/tmp) on each boot; we
# replace that copy. The EEPROM itself is never touched, and uninstalling the
# plugin brings the cape's logo back at the next boot.
LOGO="/home/fpp/media/plugins/fpp-ldp-remote-support/assets/ldp-oled.xbm"
[ -r "$LOGO" ] || exit 0
for f in /home/fpp/media/tmp/cape-image.xbm /var/tmp/cape-image.xbm; do
  [ -d "$(dirname "$f")" ] || continue
  cmp -s "$LOGO" "$f" || cp "$LOGO" "$f" 2>/dev/null
done
chown fpp:fpp /home/fpp/media/tmp/cape-image.xbm 2>/dev/null
exit 0
