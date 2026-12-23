#!/bin/sh
# Runs a command inside the test lab: a Linux network namespace with no way out.
#   sudo scripts/lab.sh python3 scripts/run_cases.py ./bmap
#
#   192.0.2.10   this machine: listeners run here, other ports refuse
#   192.0.2.250  no route to host
#   the rest of 192.0.2.0/24 never answers
#   pings        root, and user 65533 without root, but no other user
#   DNS          two.lab is .10 and .77, .10 is printer.lab, six.lab is 2001:db8::6, nothing else exists
set -eu
ns="bmap-lab-$$"
dir=$(cd "$(dirname "$0")" && pwd)
ip netns add "$ns"
mkdir -p "/etc/netns/$ns"
echo "nameserver 127.0.0.1" > "/etc/netns/$ns/resolv.conf"
echo "hosts: files dns" > "/etc/netns/$ns/nsswitch.conf"
dns=
cleanup() {
    [ -z "$dns" ] || kill "$dns" 2>/dev/null || :
    ip netns del "$ns" || :
    rm -r "/etc/netns/$ns"
}
trap cleanup EXIT
ip -n "$ns" link set lo up
ip -n "$ns" addr add 192.0.2.10/32 dev lo
# A cable to an interface that ignores what it receives: no ARP, no address.
ip -n "$ns" link add silent0 type veth peer name silent1
ip -n "$ns" link set silent0 arp off
ip -n "$ns" link set silent1 up
ip -n "$ns" link set silent0 up
ip -n "$ns" route add 192.0.2.0/24 dev silent0 src 192.0.2.10
ip -n "$ns" route add unreachable 192.0.2.250
ip netns exec "$ns" python3 "$dir/lab_dns.py" &
dns=$!
sleep 1
# Pings without root: only for group 65533. Root still has raw sockets.
ip netns exec "$ns" sh -c 'echo "65533 65533" > /proc/sys/net/ipv4/ping_group_range'
BMAP_LAB=1 ip netns exec "$ns" "$@"
