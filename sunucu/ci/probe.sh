#!/bin/bash
# GitHub'a kaydolmadan gerçek konukta tüm doğrulamaları çalıştır.
set -euo pipefail
base=$(realpath -e "$1")
test -f "$base"
dir=$(mktemp -d /var/lib/b3d-ci/probe.XXXXXXXX)
cleanup() {
    rm -f "$dir/disk.qcow2" "$dir/job" "$dir/console"
    rmdir "$dir"
}
trap cleanup EXIT
chmod 0755 "$dir"
cd "$dir"
qemu-img create -q -f qcow2 -F qcow2 -b "$base" disk.qcow2
chown b3d-ci:b3d-ci disk.qcow2
printf 'probe\n' >job
truncate -s 512 job
chmod 0444 job
log=/var/lib/b3d-ci/build/"${dir##*/}".log
echo "$log"
systemd-run --wait --pipe --collect -p User=b3d-ci -p SupplementaryGroups=kvm \
    -p WorkingDirectory="$dir" -p RuntimeMaxSec=360 -p NoNewPrivileges=true \
    /bin/bash /opt/b3d-ci/vm.sh -drive file=job,format=raw,if=virtio,readonly=on \
    </dev/null > "$log" 2>&1
# BuildKit seri konsolda son satırın başına imleç kodu ekleyebilir.
sed -E $'s/^(\033\\[[?0-9;]*[mh])+//' "$log" > "$dir/console"
for check in B3D_LISTENER_OK B3D_COMPOSE_OK B3D_BUILDKIT_OK B3D_NETWORK_OK; do
    grep -q "^$check[[:space:]]*$" "$dir/console"
    echo "$check"
done
