#!/usr/bin/env python3
"""
victor_capture.py - logging HTTPS proxy for Victor Smart-Kill (fw 2.x)

Sits between the trap and the Victor cloud. Everything the trap sends is
logged and forwarded unchanged to the real server, so the cloud (and the
old HA integration) keeps working while you capture:

  * the token in the Authorization header when the trap reports
    (/traps/<id>/history/)
  * the trap's username/password if it logs in (/api-token-auth/)
  * the token the cloud replies with

Findings are saved to victor_findings.json, all traffic to victor_traffic.log.
Requires only Python 3.8+ and openssl (for the self-signed certificate).
Port 443 requires root/admin:  sudo python3 victor_capture.py
"""
import argparse
import datetime
import http.client
import http.server
import json
import os
import random
import re
import socket
import socketserver
import ssl
import struct
import subprocess
import sys
import threading

HOSTS = ["www.victorsmartkill.com", "www.victorsmarthost.com"]
DEFAULT_HOST = HOSTS[0]
HERE = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(HERE, "victor_traffic.log")
FINDINGS_FILE = os.path.join(HERE, "victor_findings.json")
CERT = os.path.join(HERE, "victor_cert.pem")
KEY = os.path.join(HERE, "victor_key.pem")

UPSTREAM = {}          # hostname -> real IP (resolved via public DNS)
UPSTREAM_CTX = None    # TLS context towards the cloud
LOCK = threading.Lock()


# ---------------------------------------------------------------- helpers
def now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def log(text):
    line = f"[{now()}] {text}"
    print(line, flush=True)
    with LOCK, open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def resolve_via(dns_server, name):
    """Minimal A-record lookup against a public DNS, bypassing your local override."""
    tid = random.randint(0, 0xFFFF)
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\x00"
    q += struct.pack(">HH", 1, 1)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(5)
    try:
        s.sendto(q, (dns_server, 53))
        data, _ = s.recvfrom(4096)
    finally:
        s.close()
    answers = struct.unpack(">H", data[6:8])[0]
    i = 12
    while data[i] != 0:
        i += data[i] + 1
    i += 5
    for _ in range(answers):
        if data[i] & 0xC0 == 0xC0:
            i += 2
        else:
            while data[i] != 0:
                i += data[i] + 1
            i += 1
        rtype, _rclass, _ttl, rdlen = struct.unpack(">HHIH", data[i:i + 10])
        i += 10
        if rtype == 1 and rdlen == 4:
            return socket.inet_ntoa(data[i:i + 4])
        i += rdlen
    raise RuntimeError(f"no IP found for {name}")


def ensure_cert():
    if os.path.exists(CERT) and os.path.exists(KEY):
        return
    san = ",".join(f"DNS:{h}" for h in HOSTS + ["local.victorsmartkill.com"])
    cmd = ["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes",
           "-keyout", KEY, "-out", CERT, "-days", "3650",
           "-subj", f"/CN={DEFAULT_HOST}", "-addext", f"subjectAltName={san}"]
    log("Creating self-signed certificate ...")
    subprocess.run(cmd, check=True, capture_output=True)


def load_findings():
    try:
        with open(FINDINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_finding(key, **fields):
    with LOCK:
        data = load_findings()
        entry = data.setdefault(key, {})
        new = {k: v for k, v in fields.items() if v and entry.get(k) != v}
        if not new:
            return
        entry.update(new)
        entry["last_seen"] = now()
        with open(FINDINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    print("\n" + "=" * 64)
    print(f"  FOUND for {key}:")
    for k, v in new.items():
        print(f"    {k}: {v}")
    print("=" * 64 + "\n", flush=True)


def parse_json(raw):
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except ValueError:
        return None


# ---------------------------------------------------------------- upstream
class PinnedHTTPSConnection(http.client.HTTPSConnection):
    """Connects to a given IP but uses the proper hostname for SNI/Host."""

    def __init__(self, hostname, ip, context, timeout=20):
        super().__init__(hostname, 443, context=context, timeout=timeout)
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


def forward(method, upstream_host, path, headers, body):
    conn = PinnedHTTPSConnection(upstream_host, UPSTREAM[upstream_host], UPSTREAM_CTX)
    try:
        conn.request(method, path, body=body or None, headers=headers)
        resp = conn.getresponse()
        return resp.status, resp.getheaders(), resp.read()
    finally:
        conn.close()


# ---------------------------------------------------------------- server
SKIP_REQ = {"host", "content-length", "connection", "accept-encoding",
            "proxy-connection", "keep-alive"}
SKIP_RESP = {"transfer-encoding", "connection", "content-length",
             "content-encoding", "keep-alive"}
TRAP_PATH = re.compile(r"^/traps/([^/]+)/(history/)?")


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass  # we do our own logging

    def do_POST(self):
        self._handle()

    do_GET = do_PUT = do_PATCH = do_DELETE = do_POST

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        upstream_host = host if host in UPSTREAM else DEFAULT_HOST
        client = self.client_address[0]

        log(f">>> {client} {self.command} https://{host or '?'}{self.path}")
        for k, v in self.headers.items():
            log(f"    {k}: {v}")
        if body:
            log(f"    BODY: {body.decode('utf-8', 'replace')}")

        self._inspect_request(client, body)

        headers = {k: v for k, v in self.headers.items() if k.lower() not in SKIP_REQ}
        headers["Host"] = upstream_host
        try:
            status, rheaders, rbody = forward(self.command, upstream_host,
                                              self.path, headers, body)
        except Exception as exc:  # cloud down or unreachable
            log(f"!!! could not reach {upstream_host}: {exc}")
            status, rheaders = 502, [("Content-Type", "application/json")]
            rbody = b'{"detail":"upstream unreachable"}'

        log(f"<<< {status} {rbody[:2000].decode('utf-8', 'replace')}")
        self._inspect_response(client, rbody)

        self.send_response(status)
        for k, v in rheaders:
            if k.lower() not in SKIP_RESP:
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(rbody)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(rbody)

    def _inspect_request(self, client, body):
        auth = self.headers.get("Authorization", "")
        m = TRAP_PATH.match(self.path)
        if self.command == "POST" and m and m.group(2) and auth:
            token = auth.split(" ", 1)[-1].strip()
            data = parse_json(body) or {}
            save_finding(f"trap {m.group(1)}", trap_id=m.group(1), token=token,
                         ip=client, firmware=data.get("firmware_version_string"))
        if self.path.startswith("/api-token-auth"):
            data = parse_json(body) or {}
            user = data.get("username", "")
            if "@" in user:
                log("    (login from the app/HA with your account, not the trap)")
            elif user:
                save_finding(f"device {user} ({client})", username=user,
                             password=data.get("password"), ip=client)

    def _inspect_response(self, client, rbody):
        if not self.path.startswith("/api-token-auth"):
            return
        data = parse_json(rbody) or {}
        if data.get("token"):
            save_finding(f"token reply to {client}", token=data["token"], ip=client,
                         note="may be your app account if the IP is your phone/HA")


class TLSServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler, ctx=None):
        super().__init__(addr, handler)
        self.ctx = ctx

    def get_request(self):
        sock, addr = super().get_request()
        if self.ctx:
            sock.settimeout(15)
            sock = self.ctx.wrap_socket(sock, server_side=True)
        return sock, addr

    def handle_error(self, request, client_address):
        log(f"!!! connection error from {client_address[0]}: {sys.exc_info()[1]}")


# ---------------------------------------------------------------- main
def main():
    global UPSTREAM_CTX
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bind", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--http-port", type=int, default=80,
                    help="also listen unencrypted on this port (0 = off)")
    ap.add_argument("--dns", default="1.1.1.1",
                    help="public DNS used to find the cloud's real IP")
    ap.add_argument("--upstream-ip", help="force the cloud IP (skips DNS)")
    ap.add_argument("--insecure-upstream", action="store_true",
                    help="do not verify the cloud's certificate")
    args = ap.parse_args()

    for h in HOSTS:
        try:
            UPSTREAM[h] = args.upstream_ip or resolve_via(args.dns, h)
            log(f"Upstream {h} -> {UPSTREAM[h]}")
        except Exception as exc:
            log(f"Warning: could not resolve {h}: {exc}")
    if DEFAULT_HOST not in UPSTREAM and UPSTREAM:
        UPSTREAM[DEFAULT_HOST] = next(iter(UPSTREAM.values()))

    UPSTREAM_CTX = ssl.create_default_context()
    if args.insecure_upstream:
        UPSTREAM_CTX.check_hostname = False
        UPSTREAM_CTX.verify_mode = ssl.CERT_NONE

    ensure_cert()
    srv_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    srv_ctx.load_cert_chain(CERT, KEY)

    servers = [TLSServer((args.bind, args.port), Handler, srv_ctx)]
    if args.http_port:
        servers.append(TLSServer((args.bind, args.http_port), Handler))
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    log(f"Listening on {args.bind}:{args.port} (HTTPS)"
        + (f" and :{args.http_port} (HTTP)" if args.http_port else ""))
    log(f"Findings are saved to {FINDINGS_FILE}. Stop with Ctrl+C.")
    try:
        servers[0].serve_forever()
    except KeyboardInterrupt:
        log("Shutting down.")


if __name__ == "__main__":
    main()
