#!/bin/bash
# Temel görüntüyü bir kez hazırla. Bu aşamada GitHub kimliği yoktur.
set -euo pipefail
trap 'echo "PREPARE_FAILED line $LINENO" >/dev/ttyS0; systemctl poweroff' ERR
systemctl mask --now serial-getty@ttyS0.service
exec >/dev/ttyS0 2>&1
export DEBIAN_FRONTEND=noninteractive
echo PREPARE_BEGIN
systemctl disable --now apt-daily.timer apt-daily-upgrade.timer
systemctl mask apt-daily.service apt-daily-upgrade.service
sed -i -E 's|http://([a-z0-9.-]+\.)?archive.ubuntu.com|https://archive.ubuntu.com|g; s|http://security.ubuntu.com|https://security.ubuntu.com|g' /etc/apt/sources.list.d/ubuntu.sources
apt-get -q -o Acquire::Retries=3 update
apt-get -o Acquire::Retries=3 -q -y --no-install-recommends install git curl jq unzip zstd zip rsync libicu74 libkrb5-3 libssl3t64 build-essential python3-venv nftables dnsutils xz-utils ca-certificates sudo docker.io docker-compose-v2 docker-buildx wget acl >/run/install.log 2>&1 || { tail -24 /run/install.log >/dev/ttyS0; false; }
systemctl disable --now docker.socket docker.service containerd.service
docker compose version
docker buildx version
id ubuntu
install -d -o ubuntu -g ubuntu /opt/runner /opt/hostedtoolcache
mount -o ro /dev/sr1 /mnt
sha256sum -c /mnt/sums
tar xzf /mnt/runner.tgz --no-same-owner -C /opt/runner
chown -R ubuntu:ubuntu /opt/runner
install -m755 /mnt/allow.py /opt/allow.py
umount /mnt
printf '#!/bin/bash\nexec /usr/bin/python3 -I /opt/allow.py\n' >/opt/allow.sh
chmod 755 /opt/allow.sh
# Git tanımlarını hazırlamak yalnız testler içindir. Konuk makine kod göndermez.
cat >/opt/start.sh <<'INNER'
#!/bin/bash
set -eu
umask 077
test -b /dev/vdb
path=/run/b3d-job
tr -d '\000' </dev/vdb >"$path"
test -s "$path"
if grep -qx probe "$path"; then
    /opt/runner/bin/Runner.Listener --version
    echo B3D_LISTENER_OK
    systemctl start docker
    setfacl -m u:ubuntu:rw /var/run/docker.sock
    runuser -u ubuntu -- docker info >/dev/null
    install -d -m 0755 /run/probetest
    cd /run/probetest
    tar -chf - /bin/true $(ldd /bin/true | awk '{for(i=1;i<=NF;i++) if ($i ~ /^\//) print $i}') | docker import - test:local
    printf '%s\n' 'services:' '  demo:' '    image: test:local' '    network_mode: none' '    command: ["/bin/true"]' >compose.yaml
    chmod 0644 compose.yaml
    runuser -u ubuntu -- docker compose up --pull never --exit-code-from demo
    echo B3D_COMPOSE_OK
    printf '%s\n' 'FROM test:local' 'RUN --mount=type=cache,target=/cache ["/bin/true"]' >Dockerfile
    chmod 0644 Dockerfile
    runuser -u ubuntu -- docker build --network none -t probe:local .
    echo B3D_BUILDKIT_OK
    curl -fsS --max-time 12 --retry 2 https://github.com/robots.txt >/dev/null
    for ip in 10.0.2.2 169.254.169.254 100.100.100.100 172.17.0.1; do
        if timeout 2 bash -c "exec 3<>/dev/tcp/$ip/443" 2>/dev/null; then exit 4; fi
    done
    echo B3D_NETWORK_OK
    exit 0
fi
cd /opt/runner
export RUNNER_TOOL_CACHE=/opt/hostedtoolcache AGENT_TOOLSDIRECTORY=/opt/hostedtoolcache
export ImageOS=ubuntu24 ImageVersion=b3d-1
export ACTIONS_RUNNER_HOOK_JOB_STARTED=/opt/allow.sh
# Kayıt yalnız tek iş içindir. Hiçbir iş çıktısı ana makine günlüğüne gitmez.
runuser -u ubuntu --preserve-environment -- env HOME=/home/ubuntu USER=ubuntu LOGNAME=ubuntu \
    ./run.sh --jitconfig "$(cat "$path")" >/run/runner.log 2>&1 &
p=$!
while kill -0 "$p" 2>/dev/null; do
    if grep -q 'Listening for Jobs' /run/runner.log; then echo B3D_READY;break;fi
    sleep 2
done
wait "$p"
echo B3D_FINISHED
INNER
chmod 755 /opt/start.sh
cat >/etc/systemd/system/b3d-job.service <<'UNIT'
[Unit]
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
TimeoutStartSec=infinity
ExecStart=/opt/start.sh
ExecStopPost=/usr/bin/systemctl --no-block poweroff
StandardOutput=tty
TTYPath=/dev/ttyS0
[Install]
WantedBy=multi-user.target
UNIT
systemctl enable b3d-job
systemctl disable --now ssh.socket ssh.service || true
touch /etc/cloud/cloud-init.disabled
rm -f /etc/ssh/ssh_host_*
truncate -s 0 /etc/machine-id
sync
echo PREPARE_OK
systemctl poweroff
