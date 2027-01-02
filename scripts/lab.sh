#!/bin/sh
# Runs the literal cases inside the test lab: the `lab` container of compose.yaml,
# which has no network but the one made here.
#   docker compose run --rm lab ./bmap-dev
#
#   192.0.2.10   this machine: listeners run here, other ports refuse
#   192.0.2.250  no route to host
#   the rest of 192.0.2.0/24 never answers
#   2001:db8::/64 is the same over IPv6: ::10, ::250 and the rest
#   fe80::/64     on silent0: fe80::10 is this machine, the rest never answers
#   pings        root, and user 65533 without root, but no other user (compose.yaml)
#   DNS          two.lab is .10 and .77, .10 is printer.lab (printer6.lab over IPv6), six.lab is 2001:db8::6, nothing else exists
set -eu
if [ "${BMAP_LAB:-}" != 1 ]; then
    echo "lab.sh changes the network of the machine: run it with 'docker compose run --rm lab BINARY'" >&2
    exit 2
fi
cd "$(dirname "$0")/.."
echo "nameserver 127.0.0.1" > /etc/resolv.conf
ip link set lo up
ip addr add 192.0.2.10/32 dev lo
# A cable to an interface that ignores what it receives: no ARP, no address.
# Docker networks cannot do this: an address that nobody has is unreachable there, not silent.
ip link add silent0 type veth peer name silent1
ip link set silent0 arp off
ip link set silent1 up
ip link set silent0 up
ip route add 192.0.2.0/24 dev silent0 src 192.0.2.10
ip route add unreachable 192.0.2.250
ip addr replace ::1/128 dev lo
ip addr add 2001:db8::10/128 dev lo nodad
ip addr add fe80::10/64 dev silent0 nodad
ip route add 2001:db8::/64 dev silent0 src 2001:db8::10
ip route add unreachable 2001:db8::250
./bmap-tools dns &
sleep 1
# A copy that every user can run, for the cases with `run_as`.
install -m 755 "$1" /tmp/bmap
./bmap-tools cases /tmp/bmap
