"""Answers for the name helper.local on the local network (mDNS), so the page has the same address on every PC that serves it
and on every network. No server, no internet, no VPN. Only one PC holds the name: a second one waits until it is free.
usage: lan_name.py [name]  (answers until closed)"""
import socket
import struct
import sys
import threading
import time

NAME = "helper.local"
GROUP = ("224.0.0.251", 5353)


def address():
    """This PC's address on the network it is on now, None without a network."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))  # sends nothing, only picks the network card
            return s.getsockname()[0]
    except OSError:  # no way to the internet, e.g. this PC's own hotspot
        found = [i for i in socket.gethostbyname_ex(socket.gethostname())[2] if not i.startswith(("127.", "169.254."))]
        return found[0] if found else None


def wire(name):
    return b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"


def read_name(data, at):
    """The name at this place, and the place after it. Follows compression pointers, each only backwards."""
    parts, after, limit = [], None, at
    while True:
        n = data[at]
        if n == 0:
            return ".".join(parts).lower(), after or at + 1
        if n >= 0xC0:
            to = (n & 0x3F) << 8 | data[at + 1]
            after = after or at + 2
            if to >= limit:
                raise ValueError("pointer")
            at = limit = to
        else:
            parts.append(data[at + 1:at + 1 + n].decode("utf-8", "replace"))
            at += 1 + n


def questions(data):
    at, out = 12, []
    for _ in range(struct.unpack(">H", data[4:6])[0]):
        name, at = read_name(data, at)
        out.append((name, struct.unpack(">H", data[at:at + 2])[0]))
        at += 4
    return out


def answers(data):
    """(name, address, seconds it is valid) of each IPv4 record in a packet."""
    at, out = 12, []
    for _ in range(struct.unpack(">H", data[4:6])[0]):
        at = read_name(data, at)[1] + 4
    for _ in range(sum(struct.unpack(">HHH", data[6:12]))):
        name, at = read_name(data, at)
        kind, _, ttl, size = struct.unpack(">HHIH", data[at:at + 10])
        if kind == 1 and size == 4:
            out.append((name, socket.inet_ntoa(data[at + 10:at + 14]), ttl))
        at += 10 + size
    return out


class Announcer(threading.Thread):
    """holds: this PC answers for the name now."""

    def __init__(self, name=NAME):
        super().__init__(daemon=True)
        self.label, self.ip, self.holds, self.other, self.asked = name.lower(), None, False, 0.0, 0

    def reply(self, ident=0, ttl=120):
        return struct.pack(">HHHHHH", ident, 0x8400, 0, 1, 0, 0) + wire(self.label) + struct.pack(">HHIH", 1, 0x8001, ttl, 4) + socket.inet_aton(self.ip)

    def open(self, ip):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # Windows' own service uses this port too
        s.bind(("", GROUP[1]))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, socket.inet_aton(GROUP[0]) + socket.inet_aton(ip))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
        s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 255)
        s.settimeout(1)
        return s

    def handle(self, s, data, who):
        if data[2] & 0x80:
            if any(n == self.label and a != self.ip and ttl for n, a, ttl in answers(data)):
                self.other = time.time()  # another PC has the name
                self.holds = self.holds and socket.inet_aton(self.ip) < socket.inet_aton(who[0])  # both at once: the lower address keeps it
                self.asked = 0
        elif self.holds and any(n == self.label and kind in (1, 28, 255) for n, kind in questions(data)):
            if who[1] != GROUP[1]:  # a simple client: straight back to it
                s.sendto(self.reply(struct.unpack(">H", data[:2])[0]), who)
            s.sendto(self.reply(), GROUP)

    def session(self, ip):
        """On one network, until this PC's address changes."""
        self.ip, self.holds, self.asked = ip, False, 0
        ask, look = 0.0, time.time() + 10
        with self.open(ip) as s:
            while True:
                now = time.time()
                if now > look:
                    look = now + 10
                    if address() != ip:
                        return
                if not self.holds and now > ask:
                    if self.asked >= 3 and now - self.other > 5:
                        self.holds = True
                        s.sendto(self.reply(), GROUP)
                    else:
                        self.asked += 1
                        s.sendto(struct.pack(">HHHHHH", 0, 0, 1, 0, 0, 0) + wire(self.label) + struct.pack(">HH", 1, 1), GROUP)
                        ask = now + (0.5 if now - self.other > 5 else 5)
                try:
                    data, who = s.recvfrom(9000)
                    self.handle(s, data, who)
                except (socket.timeout, ConnectionResetError):
                    pass
                except (IndexError, ValueError, struct.error):
                    pass  # a broken packet from somebody else

    def run(self):
        while True:
            try:
                ip = address()
                if ip:
                    self.session(ip)
            except OSError:
                pass
            self.holds = False
            time.sleep(3)


if __name__ == "__main__":
    a = Announcer(*sys.argv[1:2])
    a.start()
    was = None
    while True:
        if a.holds != was:
            was = a.holds
            print("answering for" if was else "waiting for", a.label, a.ip, flush=True)
        time.sleep(0.5)
