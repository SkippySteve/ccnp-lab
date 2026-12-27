#!/bin/sh
# Run via SSH inside the disposable Debian VM. Keep API access inside Docker.
set -eu
api=ghcr.io/srl-labs/clab-api-server/clab-api-server@sha256:c8b8622b8fb5ff1004c13948e3bdeb16803adbc15171c7bedc8e8eee9a169b1e
web=ghcr.io/srl-labs/containerlab-web@sha256:8f3635e005e85268b24c1b3c8fb64f68da28d18c060b35c1247050ca34f9c506
label=ccnp-lab.gui=1

cleanup() {
    for id in $(docker ps -aq --filter "label=$label"); do
        docker rm -f "$id" >/dev/null
    done
    for id in $(docker network ls -q --filter "label=$label"); do
        docker network rm "$id" >/dev/null
    done
}

case "$1" in
    stop) cleanup; exit 0 ;;
    password) exec docker exec ccnp-api cat /run/gui-password ;;
    start) ;;
    *) exit 2 ;;
esac

cd "$HOME/ospf"
test -s clab.yml && test -f netlab.lock || { echo 'Deploy the lab first.' >&2; exit 1; }
if [ "$(docker ps -q --filter "label=$label" | wc -l)" -eq 2 ] &&
    docker exec ccnp-api curl -kfsS https://localhost:8090/health >/dev/null &&
    curl -fsS http://127.0.0.1:3001/api/config >/dev/null; then
    exit 0
fi
cleanup
trap cleanup EXIT
docker network create --label "$label" ccnp-gui >/dev/null
# Only the API container gets the guest's Docker socket. Never mount guest credentials.
docker run -d --name ccnp-api --label "$label" --network ccnp-gui \
    --pid host --security-opt apparmor=unconfined --cap-add SYS_PTRACE \
    --cap-add SYS_ADMIN --cap-add NET_ADMIN --log-opt max-size=5m --log-opt max-file=2 \
    -v /run/netns:/run/netns:ro -e LOG_LEVEL=info \
    -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:$PWD:ro" \
    --entrypoint /bin/sh "$api" -ec '
        umask 077
        usermod -l lab -d /home/lab admin
        chown lab /home/lab
        openssl rand -hex 16 > /run/gui-password
        printf "lab:%s\n" "$(cat /run/gui-password)" | chpasswd
        export JWT_SECRET="$(openssl rand -hex 32)"
        exec /usr/local/bin/entrypoint.sh clab-api-server
    ' >/dev/null
# The GUI's SSH terminals need a route to the nodes' management addresses.
docker network connect "$(docker inspect -f '{{.HostConfig.NetworkMode}}' clab-ospf-r1)" ccnp-api
docker run -d --name ccnp-web --label "$label" --network ccnp-gui \
    -p 127.0.0.1:3001:3001 -e WEB_TLS_ENABLE=false \
    -e CLAB_API_URL=https://ccnp-api:8090 "$web" >/dev/null
for i in $(seq 1 30); do
    if docker exec ccnp-api curl -kfsS https://localhost:8090/health >/dev/null 2>&1 &&
        curl -fsS http://127.0.0.1:3001/api/config >/dev/null 2>&1; then
        trap - EXIT
        exit 0
    fi
    sleep 1
done
echo 'Containerlab GUI did not become ready.' >&2
exit 1
