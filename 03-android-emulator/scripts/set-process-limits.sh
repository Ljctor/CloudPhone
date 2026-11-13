#!/usr/bin/env bash
# Persist emulator descriptor limits and update the running process in place.
# No Android restart, guest settings change or AVD mutation.
set -euo pipefail
TREE=$(cd "$(dirname "$0")/../.." && pwd)
# shellcheck source=../../lib/common.sh
. "$TREE/lib/common.sh"
require_root
[ -f "$CONF" ] || die "$CONF is missing: part 03 is not installed"
load_conf
unit=cloudphone-emulator.service
dest=/etc/systemd/system/$unit.d
install -d -m 755 "$dest"
if ! cmp -s "$TREE/03-android-emulator/files/systemd/cloudphone-emulator-limits.conf" "$dest/limits.conf"; then
  install -m 644 "$TREE/03-android-emulator/files/systemd/cloudphone-emulator-limits.conf" "$dest/limits.conf"
  systemctl daemon-reload
fi
systemctl is-active --quiet "$unit" || exit 0
pid=$(systemctl show "$unit" -p MainPID --value)
soft=$(systemctl show "$unit" -p LimitNOFILESoft --value)
hard=$(systemctl show "$unit" -p LimitNOFILE --value)
python3 - "$pid" "$soft" "$hard" "$SDK/emulator" <<'PY'
import os, resource, subprocess, sys
pid, soft, hard = map(int, sys.argv[1:4])
prefix = os.path.realpath(sys.argv[4]) + '/'
if pid <= 1 or not os.path.realpath(f'/proc/{pid}/exe').startswith(prefix):
    raise SystemExit('Refusing descriptor change: emulator executable not confirmed')
current = int(subprocess.check_output(['systemctl', 'show', 'cloudphone-emulator.service',
                                      '-p', 'MainPID', '--value'], text=True))
if current != pid:
    raise SystemExit('Emulator changed during inspection; no limit applied')
old = resource.prlimit(pid, resource.RLIMIT_NOFILE)
def raised(value, wanted):
    return value if value == resource.RLIM_INFINITY else max(value, wanted)
if soft < old[0] and len(os.listdir(f'/proc/{pid}/fd')) + 32 >= soft:
    raise SystemExit('Refusing to lower the active limit below current descriptor use')
target = (soft, raised(old[1], hard))
if target != old:
    resource.prlimit(pid, resource.RLIMIT_NOFILE, target)
actual = resource.prlimit(pid, resource.RLIMIT_NOFILE)
if actual != target:
    raise SystemExit('Descriptor limit readback failed')
print(f'Emulator PID {pid}: descriptor soft/hard limits {actual[0]}/{actual[1]}; Android kept running')
PY
