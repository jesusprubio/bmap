"""DNS server of the test lab: answers NXDOMAIN to every question (RFC 1035)."""
import socket

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("127.0.0.1", 53))
while True:
    query, peer = sock.recvfrom(512)
    if len(query) < 17:
        continue
    end = query.index(0, 12) + 5
    # QR, RD, RA and RCODE 3; one question and no records.
    sock.sendto(query[:2] + b"\x81\x83\x00\x01" + bytes(6) + query[12:end], peer)
