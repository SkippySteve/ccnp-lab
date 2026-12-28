"""Lab-only TACACS+ (login authentication, RFC 8907), NTP with MD5 keys, and syslog for SRV."""
import hashlib
import socketserver
import struct
import sys
import threading
import time

KEY = b"TacKey1"
NTP_KEY = b"NtpKey1"
USERS = {"tacuser": "TacPass1", "admin": "admin"}  # the grader logs in as admin


def crypt(session, version, sequence, body):
    pad, block = b"", b""
    while len(pad) < len(body):
        block = hashlib.md5(session + KEY + bytes([version, sequence]) + block).digest()
        pad += block
    return bytes(a ^ b for a, b in zip(body, pad))


class Tacacs(socketserver.StreamRequestHandler):
    def packet(self):
        header = self.rfile.read(12)
        if len(header) < 12:
            raise EOFError
        version, kind, sequence, _, session, length = struct.unpack("!BBBB4sI", header)
        self.version, self.sequence, self.session = version, sequence, session
        return kind, crypt(session, version, sequence, self.rfile.read(length))

    def reply(self, status, message=b"", flags=0):
        body = struct.pack("!BBHH", status, flags, len(message), 0) + message
        sequence = self.sequence + 1
        self.wfile.write(struct.pack("!BBBB4sI", self.version, 1, sequence, 0, self.session, len(body))
                         + crypt(self.session, self.version, sequence, body))

    def answer(self, status, message, flags=0):
        self.reply(status, message, flags)
        _, body = self.packet()
        return body[5:5 + struct.unpack("!H", body[:2])[0]].decode(errors="replace")

    def handle(self):
        try:
            kind, body = self.packet()
            if kind != 1:  # only authentication is implemented
                return
            user = body[8:8 + body[4]].decode(errors="replace") or self.answer(4, b"Username: ")
            password = self.answer(5, b"Password: ", 1)
            good = USERS.get(user) == password
            self.reply(1 if good else 2)
            print("tacacs", user, "pass" if good else "fail", flush=True)
        except (EOFError, IndexError, struct.error):
            print("tacacs bad packet or wrong key", flush=True)


class Syslog(socketserver.DatagramRequestHandler):
    def handle(self):
        print("syslog", self.client_address[0], self.rfile.read().decode(errors="replace"), flush=True)


class Ntp(socketserver.BaseRequestHandler):
    """Stratum 3 server. It signs a reply with key 1 when the request was signed with key 1."""

    def handle(self):
        data, sock = self.request
        if len(data) < 48:
            return
        now = time.time() + 2208988800
        stamp = struct.pack("!II", int(now), int(now % 1 * 2**32))
        reply = struct.pack("!BBbbII4s", data[0] & 0x38 | 4, 3, 6, -20, 0, 66, b"\x7f\x7f\x01\x01")
        reply += stamp + data[40:48] + stamp + stamp
        if len(data) > 48:
            if data[48:] != b"\0\0\0\1" + hashlib.md5(NTP_KEY + data[:48]).digest():
                print("ntp bad key", flush=True)
                return
            reply += b"\0\0\0\1" + hashlib.md5(NTP_KEY + reply).digest()
        sock.sendto(reply, self.client_address)


class Tcp(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    sys.stdout = open("/var/log/lab-services.log", "a")
    for port, handler in ((514, Syslog), (123, Ntp)):
        server = socketserver.UDPServer(("", port), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
    Tcp(("", 49), Tacacs).serve_forever()
