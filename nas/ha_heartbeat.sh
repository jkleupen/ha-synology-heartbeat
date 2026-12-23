#!/bin/sh
# HA heartbeat for Synology NAS - identical on every NAS (no per-NAS edits).
# The NAS identifies itself by its own hostname (DSM Control Panel > Info Center > Server name).
HOOK_URL="https://hooks.nabu.casa/REPLACE_WITH_YOUR_WEBHOOK_URL"
NAME=$(hostname)
[ -z "$NAME" ] && NAME="unknown"
VOL="/volume1"

# DSM version
. /etc.defaults/VERSION
DSM="${productversion}-${buildnumber}"
[ -n "$smallfixnumber" ] && [ "$smallfixnumber" != "0" ] && DSM="$DSM Update $smallfixnumber"

UPTIME=$(cut -d. -f1 /proc/uptime)

# Volume: mounted? then size/used/avail in KB
if grep -q " $VOL " /proc/mounts; then
  MOUNTED=true
  set -- $(df -kP "$VOL" | awk 'NR==2{print $2, $3, $4}')
  SIZE=$1; USED=$2; AVAIL=$3
else
  MOUNTED=false; SIZE=0; USED=0; AVAIL=0
fi

# Update checks, cached for 6 hours
CACHE=/tmp/ha_heartbeat_updates
if [ ! -f "$CACHE" ] || [ -n "$(find "$CACHE" -mmin +360 2>/dev/null)" ]; then
  R=$(synowebapi --exec api=SYNO.Core.Upgrade.Server method=check version=1 2>/dev/null | tr -d ' \n')
  case "$R" in
    *'"available":false'*'"success":true'*) DSMUP=no ;;
    *'"available":true'*'"success":true'*)  DSMUP=yes ;;
    *) DSMUP=unknown ;;
  esac
  P=$(synopkg checkupdateall 2>/dev/null | tr -d ' \n')
  case "$P" in
    "[]") PKGUP=no ;;
    "["*"]") PKGUP=yes ;;
    *) PKGUP=unknown ;;
  esac
  PKGINFO=$(echo "$P" | tr -d '"\\' | cut -c1-200)
  echo "$DSMUP|$PKGUP|$PKGINFO" > "$CACHE"
fi
DSMUP=$(cut -d'|' -f1 "$CACHE"); PKGUP=$(cut -d'|' -f2 "$CACHE"); PKGINFO=$(cut -d'|' -f3- "$CACHE")

# Battery backup (UPS) on USB, if any. All values stay empty without one.
UPS=$(/usr/bin/upsc ups@localhost 2>/dev/null)
ups_value() { echo "$UPS" | awk -F': ' -v k="$1" '$1==k{print $2; exit}' | tr -d '"\\' | cut -c1-60; }
ups_number() { V=$(ups_value "$1" | grep -E '^[0-9]+(\.[0-9]+)?$'); echo "${V:-null}"; }
UPSSTATUS=$(ups_value ups.status)
UPSMODEL=$(ups_value ups.model)
UPSJSON="\"ups_status\":\"$UPSSTATUS\",\"ups_model\":\"$UPSMODEL\",\"ups_charge\":$(ups_number battery.charge),\"ups_runtime_s\":$(ups_number battery.runtime),\"ups_load\":$(ups_number ups.load)"

PAYLOAD="{\"name\":\"$NAME\",\"dsm\":\"$DSM\",\"uptime\":$UPTIME,\"vol_mounted\":$MOUNTED,\"vol_size_kb\":$SIZE,\"vol_used_kb\":$USED,\"vol_avail_kb\":$AVAIL,\"dsm_update\":\"$DSMUP\",\"pkg_update\":\"$PKGUP\",\"pkg_info\":\"$PKGINFO\",$UPSJSON}"

for TRY in 1 2 3; do
  HTTP=$(curl -s -m 20 -o /dev/null -w '%{http_code}' -X POST -H "Content-Type: application/json" -d "$PAYLOAD" "$HOOK_URL")
  RC=$?
  case "$HTTP" in 2*) break ;; esac
  sleep 10
done
echo "$(date '+%F %T') try=$TRY http=$HTTP curl_rc=$RC" >> /tmp/ha_heartbeat.log
tail -n 200 /tmp/ha_heartbeat.log > /tmp/ha_heartbeat.log.tmp && mv /tmp/ha_heartbeat.log.tmp /tmp/ha_heartbeat.log
