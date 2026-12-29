#!/bin/bash
# Donanım desteği yoksa çalıştırma. Ana sistemin diskini paylaşma.
set -euo pipefail
guest=(-smp 3 -m 5120)
if [[ ${B3D_WEB:-0} == 1 ]]; then
    guest=(-smp 5 -m 6144)
fi
exec /usr/bin/qemu-system-x86_64 -nodefaults -no-user-config -no-reboot \
    -machine q35,accel=kvm -cpu host "${guest[@]}" -display none -serial stdio \
    -sandbox on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny \
    -nic user,model=virtio-net-pci,ipv6=off -device virtio-rng-pci \
    -drive file=disk.qcow2,format=qcow2,if=virtio,discard=unmap "$@"
