#!/bin/bash
# Önce Ubuntu'nun imzalı SHA256SUMS dosyasını doğrulayın.
set -euo pipefail
cd /var/lib/b3d-ci/build
image=noble-server-cloudimg-amd64.img
pin=D2EB44626FDDC30B513D5BB71A5D6C4C7DB87C81
export GNUPGHOME="$PWD/keys"
mkdir -p -m0700 "$GNUPGHOME"
if ! test -e "$image"; then
    curl -fsSL "https://keyserver.ubuntu.com/pks/lookup?op=get&search=0x$pin" | gpg --batch --import
    for file in SHA256SUMS SHA256SUMS.gpg "$image"; do
        curl -fsSL --retry 3 -o "$file" "https://cloud-images.ubuntu.com/noble/current/$file"
    done
fi
gpg --batch --status-fd=1 --verify SHA256SUMS.gpg SHA256SUMS | grep -F "VALIDSIG $pin "
test ! -e /var/lib/b3d-ci/base-v4.qcow2 || { echo 'Önce çalışan makineleri boşaltın.'; exit 1; }
grep -E '[ *]noble-server-cloudimg-amd64.img$' SHA256SUMS | sha256sum -c -
base=/var/lib/b3d-ci/prepare-v4
install -d -m 0755 "$base"
install -d -m 0700 iso
install -m 0644 /opt/b3d-ci/allow.py iso/allow.py
version=2.338.2
hash=baebf204307bac6193480852732f0aba2ae97b6c5597c244f4d5558390147c40
if ! test -s iso/runner.tgz; then
    curl -fsSL --retry 3 -o iso/runner.tgz "https://github.com/actions/runner/releases/download/v$version/actions-runner-linux-x64-$version.tar.gz"
fi
echo "$hash  iso/runner.tgz" | sha256sum -c -
echo "$hash  /mnt/runner.tgz" >iso/sums
genisoimage -quiet -J -R -V b3dtools -o "$base/tools.iso" iso
cat >net.yaml <<'NET'
version: 2
ethernets:
  wan:
    match: {name: "en*"}
    dhcp4: true
    dhcp4-overrides: {use-dns: false}
    nameservers: {addresses: [1.1.1.1,9.9.9.9]}
NET
cloud-localds --network-config net.yaml "$base/seed.iso" /opt/b3d-ci/prepare.sh
test ! -f "$base/disk.qcow2"
install -o b3d-ci -g b3d-ci -m 0600 "$image" "$base/disk.qcow2"
qemu-img resize "$base/disk.qcow2" 30G
cd "$base"
systemd-run --unit=b3d-ci-build --wait --pipe --collect -p User=b3d-ci -p SupplementaryGroups=kvm \
    -p WorkingDirectory="$base" -p RuntimeMaxSec=1200 -p NoNewPrivileges=true \
    /bin/bash /opt/b3d-ci/vm.sh -drive file=seed.iso,media=cdrom,readonly=on \
    -drive file=tools.iso,media=cdrom,readonly=on </dev/null > /var/lib/b3d-ci/build/setup.log 2>&1
grep -q '^PREPARE_OK' /var/lib/b3d-ci/build/setup.log
chown root:root disk.qcow2
chmod 0444 disk.qcow2
bash /opt/b3d-ci/probe.sh "$base/disk.qcow2"
mv disk.qcow2 /var/lib/b3d-ci/base-v4.qcow2
