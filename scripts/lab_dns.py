"""DNS server of the test lab (RFC 1035). Knows three names and answers "no such
host" to everything else."""
import socket

A, PTR, AAAA = 1, 12, 28
RECORDS = {
    ("two.lab", A): [socket.inet_aton("192.0.2.10"), socket.inet_aton("192.0.2.77")],
    ("six.lab", AAAA): [socket.inet_pton(socket.AF_INET6, "2001:db8::6")],
    ("10.2.0.192.in-addr.arpa", PTR): [b"\x07printer\x03lab\x00"],
}
KNOWN = {name for name, _ in RECORDS}

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", 53))
while True:
    query, peer = sock.recvfrom(512)
    if len(query) < 17:
        continue
    labels, at = [], 12
    while query[at]:
        labels.append(query[at + 1:at + 1 + query[at]].decode().lower())
        at += query[at] + 1
    end, name = at + 5, ".".join(labels)
    found = RECORDS.get((name, int.from_bytes(query[at + 1:at + 3], "big")), [])
    # QR, RD, RA; RCODE 3 when the name does not exist. One question.
    flags = b"\x81\x80" if name in KNOWN else b"\x81\x83"
    answers = b"".join(b"\xc0\x0c" + query[at + 1:end] + (60).to_bytes(4, "big") + len(r).to_bytes(2, "big") + r for r in found)
    sock.sendto(query[:2] + flags + b"\x00\x01" + len(found).to_bytes(2, "big") + bytes(4) + query[12:end] + answers, peer)
