#!/bin/bash
# Poll the GKLM guest from the machine running Terraform.
# Each attempt is a new SSH connection. A failed connection, or one hostnamectl
# or stat failure, is an exit other than 2 and is retried. Exit 2 from the
# remote check means the detached install failed and the wait stops.
set -u

: "${HOST:?}"
: "${KEY:?}"
: "${MODE:?}"
ATTEMPTS="${ATTEMPTS:-180}"
SLEEP_SECONDS="${SLEEP_SECONDS:-10}"

run_check() {
  ssh \
    -i "$KEY" \
    -o BatchMode=yes \
    -o IdentitiesOnly=yes \
    -o StrictHostKeyChecking=no \
    -o UserKnownHostsFile=/dev/null \
    -o ConnectTimeout=15 \
    -o ConnectionAttempts=1 \
    -o ServerAliveInterval=5 \
    -o ServerAliveCountMax=2 \
    -o LogLevel=ERROR \
    "root@${HOST}" \
    timeout 20 bash -s "$1" <<'REMOTE'
mode=$1
case "$mode" in
  selinux)
    if [ ! -f /var/lib/gklm-selinux-reboot-done ]; then
      exit 1
    fi
    marker_epoch=$(stat -c %Y /var/lib/gklm-selinux-reboot-done 2>/dev/null || true)
    boot_epoch=$(awk '/^btime / {print $2}' /proc/stat 2>/dev/null || true)
    hn=$(hostnamectl --static 2>/dev/null || true)
    etc_hn=$(tr -d '[:space:]' < /etc/hostname 2>/dev/null || true)
    if [ -z "$hn" ] || [ "$hn" = "localhost" ] || [ "$hn" = "localhost.localdomain" ]; then
      exit 1
    fi
    if [ -n "$marker_epoch" ] && [ -n "$boot_epoch" ] && [ -n "$etc_hn" ] && [ "$boot_epoch" -ge "$marker_epoch" ] && [ "$hn" = "$etc_hn" ]; then
      exit 0
    fi
    exit 1
    ;;
  either|complete)
    status_file=/opt/gklm-install/install-status
    if [ -f "$status_file" ]; then
      status=$(tr -d '[:space:]' < "$status_file" || true)
      if [ "$status" != "0" ]; then
        echo "GKLM install failed with status ${status:-empty}" >&2
        exit 2
      fi
      if [ "$mode" = "complete" ]; then
        if [ -f /opt/gklm-install/install-complete ]; then
          exit 0
        fi
        echo "GKLM install exited 0 but did not write install-complete" >&2
        exit 2
      fi
      if [ -f /opt/gklm-install/install-complete ] || [ -f /opt/gklm-install/reboot-required ]; then
        exit 0
      fi
      echo "GKLM install exited 0 without install-complete or reboot-required" >&2
      exit 2
    fi
    unit=""
    if [ -f /opt/gklm-install/install.unit ]; then
      unit=$(tr -d '[:space:]' < /opt/gklm-install/install.unit || true)
    fi
    if [ -n "$unit" ] && systemctl is-active --quiet "$unit"; then
      exit 1
    fi
    if [ -n "$unit" ]; then
      result=$(systemctl show -p Result --value "$unit" 2>/dev/null || true)
      case "$result" in
        exit-code|signal|timeout|core-dump|watchdog|start-limit|start-limit-hit)
          echo "GKLM install unit $unit failed ($result)" >&2
          exit 2
          ;;
      esac
    fi
    if [ -f /opt/gklm-install/run-started ]; then
      start_epoch=$(tr -d '[:space:]' < /opt/gklm-install/run-started || true)
      if [ -n "$start_epoch" ]; then
        if [ -f /opt/gklm-install/install-complete ]; then
          marker_epoch=$(stat -c %Y /opt/gklm-install/install-complete 2>/dev/null || true)
          if [ -n "$marker_epoch" ] && [ "$marker_epoch" -ge "$start_epoch" ]; then
            exit 0
          fi
        fi
        if [ "$mode" = "either" ] && [ -f /opt/gklm-install/reboot-required ]; then
          marker_epoch=$(stat -c %Y /opt/gklm-install/reboot-required 2>/dev/null || true)
          if [ -n "$marker_epoch" ] && [ "$marker_epoch" -ge "$start_epoch" ]; then
            exit 0
          fi
        fi
      fi
    fi
    exit 1
    ;;
  reboot)
    if [ -f /opt/gklm-install/install-complete ]; then
      exit 0
    fi
    if [ ! -f /opt/gklm-install/reboot-required ]; then
      echo "GKLM install finished without install-complete or reboot-required" >&2
      exit 2
    fi
    marker_epoch=$(stat -c %Y /opt/gklm-install/reboot-required 2>/dev/null || true)
    boot_epoch=$(awk '/^btime / {print $2}' /proc/stat 2>/dev/null || true)
    if [ -n "$marker_epoch" ] && [ -n "$boot_epoch" ] && [ "$boot_epoch" -ge "$marker_epoch" ]; then
      exit 0
    fi
    exit 1
    ;;
  probe)
    if [ -f /opt/gklm-install/second-run ]; then
      exit 0
    fi
    if [ -f /opt/gklm-install/install-complete ]; then
      exit 10
    fi
    exit 1
    ;;
  *)
    echo "unknown GKLM remote check: $mode" >&2
    exit 2
    ;;
esac
REMOTE
}

poll_until() {
  fatal_code="$1"
  shift
  i=0
  while [ "$i" -lt "$ATTEMPTS" ]; do
    if "$@"; then
      return 0
    else
      rc=$?
    fi
    if [ -n "$fatal_code" ] && [ "$rc" -eq "$fatal_code" ]; then
      return "$rc"
    fi
    i=$((i + 1))
    if [ "$SLEEP_SECONDS" -gt 0 ]; then
      sleep "$SLEEP_SECONDS"
    fi
  done
  return 1
}

case "$MODE" in
  selinux)
    if poll_until "" run_check selinux; then
      exit 0
    fi
    echo "timed out waiting for the SELinux reboot to finish" >&2
    exit 1
    ;;
  either|complete)
    if poll_until 2 run_check "$MODE"; then
      exit 0
    else
      rc=$?
    fi
    if [ "$rc" -eq 2 ]; then
      echo "detached GKLM install failed" >&2
      exit 1
    fi
    echo "timed out waiting for the GKLM install" >&2
    exit 1
    ;;
  reboot)
    if poll_until 2 run_check reboot; then
      exit 0
    else
      rc=$?
    fi
    if [ "$rc" -eq 2 ]; then
      echo "GKLM install finished without install-complete or reboot-required" >&2
      exit 1
    fi
    echo "timed out waiting for the Db2 reboot to finish" >&2
    exit 1
    ;;
  followup)
    i=0
    while [ "$i" -lt "$ATTEMPTS" ]; do
      if run_check probe; then
        if poll_until 2 run_check complete; then
          exit 0
        else
          rc=$?
        fi
        if [ "$rc" -eq 2 ]; then
          echo "detached GKLM install failed" >&2
          exit 1
        fi
        echo "timed out waiting for the GKLM install" >&2
        exit 1
      else
        rc=$?
      fi
      if [ "$rc" -eq 10 ]; then
        exit 0
      fi
      if [ "$rc" -eq 2 ]; then
        echo "detached GKLM install failed" >&2
        exit 1
      fi
      i=$((i + 1))
      if [ "$SLEEP_SECONDS" -gt 0 ]; then
        sleep "$SLEEP_SECONDS"
      fi
    done
    echo "timed out waiting for the GKLM install" >&2
    exit 1
    ;;
  *)
    echo "unknown GKLM wait mode: $MODE" >&2
    exit 1
    ;;
esac
