#!/bin/bash
# Yalnız bu hizmetin ağ trafiğini sınırla. Sistemin diğer kurallarını değiştirme.
set -euo pipefail
uid=$(id -u b3d-ci)
test "$uid" -gt 0
# Tek işlemde yenile. Adres değişince de ana makineye erişim açılmasın.
nft -f - <<EOF
destroy table inet b3d_ci
table inet b3d_ci {
    chain output {
        type filter hook output priority -20; policy accept;
        meta skuid $uid jump guest
    }
    chain guest {
        meta nfproto ipv6 counter drop
        fib daddr type != unicast counter drop
        oifname != "$(ip -4 route get 1.1.1.1 | awk '{for(i=1;i<=NF;i++) if ($i=="dev") print $(i+1)}')" counter drop
        ip daddr { 0.0.0.0/8, 10.0.0.0/8, 100.64.0.0/10, 127.0.0.0/8, 169.254.0.0/16, 172.16.0.0/12, 192.0.0.0/24, 192.168.0.0/16, 198.18.0.0/15, 224.0.0.0/4, 240.0.0.0/4 } counter drop
        ip daddr { 1.1.1.1, 9.9.9.9 } udp dport 53 accept
        ip daddr { 1.1.1.1, 9.9.9.9 } tcp dport 53 accept
        tcp dport { 80, 443 } accept
        counter drop
    }
}
EOF

# Sayaçlar değişse bile zincirin tamamı aynı kalmalı.
umask 077
nft -s list table inet b3d_ci > /run/b3d-ci-policy.new
mv -f /run/b3d-ci-policy.new /run/b3d-ci-policy
