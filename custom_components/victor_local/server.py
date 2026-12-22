"""Local HTTPS server that receives Victor Smart-Kill trap reports.

The trap posts to https://www.victorsmartkill.com/traps/<id>/history/ with an
``Authorization: token <...>`` header. It does not validate the server
certificate, so a self-signed one is enough. This server answers in the same
shape the real cloud does (always ``do_upgrade: false``) and updates the
Home Assistant entities from the posted JSON.

Everything is local by default. Forwarding to the real cloud is optional and
off unless turned on in the options.
"""
from __future__ import annotations

import datetime
import ipaddress
import json
import logging
import random
import socket
import ssl
import struct
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from aiohttp import web

from homeassistant.config_entries import SOURCE_INTEGRATION_DISCOVERY
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import discovery_flow
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_send
from homeassistant.helpers.storage import Store

from .const import DOMAIN, EVENT_CATCH, SIGNAL_UPDATE, TRAP_HOSTNAMES

_LOGGER = logging.getLogger(__name__)

CERT_DIR_NAME = "victor_local"
CERT_FILE = "cert.pem"
KEY_FILE = "key.pem"

STORE_KEY = "victor_local_counts"
STORE_VERSION = 1


class VictorLocalServer:
    """A single shared aiohttp server for all configured traps."""

    def __init__(self, hass: HomeAssistant, port: int) -> None:
        self.hass = hass
        self.port = port
        self.forward = False
        self._upstream_ip: str | None = None
        # trap_id -> {"token": str, "name": str, "serial": str, "address": str}
        self.traps: dict[str, dict[str, str]] = {}
        # Reports from traps that are not configured yet, kept so a trap added
        # through discovery shows its values at once:
        # trap_id -> {"token", "body", "raw", "ip", "at"}
        self._pending: dict[str, dict[str, Any]] = {}
        # trap_id -> {"data": dict, "raw": str, "last_seen": datetime}
        self.data: dict[str, dict[str, Any]] = {}
        # Persistent per-trap catch bookkeeping, survives restarts:
        # trap_id -> {"count": int, "last_present": int|None}
        self._store = Store(hass, STORE_VERSION, STORE_KEY)
        self._counts: dict[str, dict[str, Any]] = {}
        self._runner: web.AppRunner | None = None
        self._site: web.TCPSite | None = None

    # ------------------------------------------------------------------ config
    @callback
    def register_trap(
        self,
        trap_id: str,
        token: str,
        name: str,
        serial: str | None = None,
        address: str | None = None,
    ) -> None:
        self.traps[trap_id] = {
            "token": token,
            "name": name,
            "serial": _norm_serial(serial),
            "address": (address or "").strip(),
        }
        # A trap added through discovery: apply the report that found it.
        pending = self._pending.pop(trap_id, None)
        if pending is not None and pending["token"] == token:
            self.hass.async_create_task(
                self._store_update(
                    trap_id, pending["body"], pending["raw"], pending["ip"], pending["at"]
                )
            )

    @callback
    def unregister_trap(self, trap_id: str) -> None:
        self.traps.pop(trap_id, None)

    @callback
    def pending_ids(self) -> list[str]:
        """Traps that reported but are not added yet (ids only, no tokens)."""
        return list(self._pending)

    @callback
    def latest(self, trap_id: str) -> dict[str, Any] | None:
        return self.data.get(trap_id)

    @callback
    def count(self, trap_id: str) -> int:
        """Locally counted catches for this trap (fw 2.x never sends a total)."""
        return int(self._counts.get(trap_id, {}).get("count", 0))

    @callback
    def last_kill_date(self, trap_id: str) -> datetime.datetime | None:
        """When the last catch was detected (set locally, survives restart)."""
        return _parse_dt(self._counts.get(trap_id, {}).get("last_kill_date"))

    @callback
    def last_report_date(self, trap_id: str) -> datetime.datetime | None:
        """When the trap last reported (survives restart)."""
        return _parse_dt(self._counts.get(trap_id, {}).get("last_report_date"))

    @callback
    def last_ip(self, trap_id: str) -> str | None:
        """Address the trap last reported from (survives restart)."""
        return self._counts.get(trap_id, {}).get("last_ip") or None

    async def reset_count(self, trap_id: str) -> None:
        # Clear last_present too, otherwise a reset taken while the last seen
        # value was 1 would make the next real catch look like the same
        # un-emptied one and go uncounted. None re-arms detection, so the next
        # kills_present=1 counts.
        entry = self._counts.setdefault(trap_id, {})
        entry["count"] = 0
        entry["last_present"] = None
        await self._store.async_save(self._counts)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(trap_id))

    async def add_catch(self, trap_id: str) -> None:
        """Count a catch the trap never reported (e.g. found on a visual check).

        Raises the total and sets last kill date to now. Detection state is left
        alone, and no catch event is fired, so notification automations stay
        quiet for a manual correction.
        """
        entry = self._counts.setdefault(trap_id, {})
        entry["count"] = int(entry.get("count", 0)) + 1
        entry["last_kill_date"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        await self._store.async_save(self._counts)
        _LOGGER.info(
            "Catch added manually on trap %s; local total now %s", trap_id, entry["count"]
        )
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(trap_id))

    # ------------------------------------------------------------- lifecycle
    async def start(self) -> None:
        self._counts = await self._store.async_load() or {}
        # Restore the last report so battery/RSSI/capture etc. are populated
        # straight after a restart instead of waiting up to a day for the trap.
        for trap_id, entry in self._counts.items():
            body = entry.get("last_body")
            last_seen = _parse_dt(entry.get("last_report_date"))
            if body is not None and last_seen is not None:
                self.data[trap_id] = {"data": body, "raw": "", "last_seen": last_seen}
        cert_file, key_file = await self.hass.async_add_executor_job(self._ensure_cert)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        await self.hass.async_add_executor_job(ctx.load_cert_chain, cert_file, key_file)

        app = web.Application()
        app.router.add_post("/traps/{trap_id}/history/", self._handle_history)
        app.router.add_post("/traps/{trap_id}/history", self._handle_history)
        app.router.add_post("/api-token-auth/", self._handle_token_auth)
        app.router.add_post("/api-token-auth", self._handle_token_auth)
        app.router.add_route("*", "/{tail:.*}", self._handle_other)

        self._runner = web.AppRunner(app)
        await self._runner.setup()
        self._site = web.TCPSite(self._runner, host="0.0.0.0", port=self.port, ssl_context=ctx)
        await self._site.start()
        _LOGGER.info("Victor local server listening on port %s (forward=%s)", self.port, self.forward)

    async def stop(self) -> None:
        if self._site is not None:
            await self._site.stop()
            self._site = None
        if self._runner is not None:
            await self._runner.cleanup()
            self._runner = None
        _LOGGER.info("Victor local server stopped")

    # -------------------------------------------------------------- handlers
    async def _handle_history(self, request: web.Request) -> web.Response:
        trap_id = request.match_info["trap_id"]
        raw = await request.read()
        body = _parse_json(raw)
        token = _bearer(request.headers.get("Authorization", ""))

        ip = request.remote or ""

        known = self.traps.get(trap_id)
        if known is None:
            self._discover(trap_id, token, body, raw, ip)
        elif known["token"] != token:
            _LOGGER.warning(
                "Trap %s (from %s) sent a report with a token that does not match "
                "the configured one; report ignored.",
                trap_id,
                ip or "?",
            )
        elif body is not None:
            _LOGGER.info(
                "Report from trap %s (%s) at %s: token ok, activity_type=%s, "
                "kills_present=%s, battery=%s%%, rssi=%s",
                trap_id,
                known["name"],
                ip or "?",
                body.get("activity_type"),
                body.get("kills_present"),
                body.get("battery_level"),
                body.get("wireless_network_rssi"),
            )
            await self._store_update(trap_id, body, raw.decode("utf-8", "replace"), ip)
        else:
            _LOGGER.warning(
                "Trap %s (from %s) sent a report that could not be read: %s",
                trap_id,
                ip or "?",
                _summary(raw),
            )

        upstream = await self._maybe_forward(request, raw)
        if upstream is not None:
            return upstream
        return web.json_response(_cloud_reply(trap_id, body))

    async def _handle_token_auth(self, request: web.Request) -> web.Response:
        """Answer a trap that re-authenticates with its own stored token.

        The trap posts its serial as ``username`` (plus a password) and checks
        the token we return against the value in its firmware, so only its
        real, previously captured token works. A new token cannot be made up.

        The token is only ever handed to a request that comes from the trap's
        own address: the address it last reported from, or one configured in
        the trap's options. Among the traps at that address, the serial picks
        the right one; with a single trap at that address the serial is learned.
        Everything else is refused, so no other device on the network can
        obtain a token by asking for it.
        """
        raw = await request.read()
        if self.forward:
            upstream = await self._maybe_forward(request, raw)
            if upstream is not None:
                return upstream

        username = _norm_serial(_auth_username(raw, request.content_type))
        ip = request.remote or ""
        trap_id, how = self._match_auth(username, ip)

        if trap_id is None:
            _LOGGER.warning(
                "Refused a re-authentication from %s (serial %s): %s. If this is "
                "a trap whose address changed (for example after a Wi-Fi "
                "change), enter its new address and serial in the trap's options "
                "(Settings > Devices & Services > Victor Smart-Kill Local > "
                "Configure); the trap retries later.",
                ip or "?",
                username or "?",
                how,
            )
            return web.json_response(
                {"non_field_errors": ["Unable to log in with provided credentials."]},
                status=400,
            )

        if username and how == "address":
            entry = self._counts.setdefault(trap_id, {})
            if entry.get("serial") != username:
                entry["serial"] = username
                await self._store.async_save(self._counts)
        _LOGGER.info(
            "Trap %s re-authenticated from %s (serial %s, matched by %s); "
            "returned its token.",
            trap_id,
            ip or "?",
            username or "?",
            how,
        )
        return web.json_response({"token": self.traps[trap_id]["token"]})

    @callback
    def _addresses(self, trap_id: str) -> set[str]:
        """Addresses a trap is known to use: configured and last reported from."""
        found = {
            self.traps.get(trap_id, {}).get("address") or "",
            self._counts.get(trap_id, {}).get("last_ip") or "",
        }
        found.discard("")
        return found

    @callback
    def _match_auth(self, username: str, ip: str) -> tuple[str | None, str]:
        """Return (trap_id, how) or (None, reason). Never matches on serial alone."""
        if not ip:
            return None, "no source address"
        candidates = [t for t in self.traps if ip in self._addresses(t)]
        if not candidates:
            return None, "the address is not a known trap address"
        if username:
            for trap_id in candidates:
                if self.traps[trap_id].get("serial") == username:
                    return trap_id, "serial and address"
            for trap_id in candidates:
                if self._counts.get(trap_id, {}).get("serial") == username:
                    return trap_id, "learned serial and address"
        if len(candidates) == 1:
            trap_id = candidates[0]
            known = self.traps[trap_id].get("serial") or self._counts.get(
                trap_id, {}
            ).get("serial")
            if username and known and known != username:
                return None, "the serial does not match the trap at this address"
            return trap_id, "address"
        return None, "several traps share this address; configure their serials"

    @callback
    def _discover(
        self, trap_id: str, token: str, body: dict[str, Any] | None, raw: bytes, ip: str
    ) -> None:
        """An unconfigured trap reported: offer it in the UI with its token filled in."""
        if not trap_id.isdigit() or len(token) < 20:
            _LOGGER.warning(
                "Unknown trap %s reported without a usable token; ignored.", trap_id
            )
            return
        if body is not None:
            self._pending[trap_id] = {
                "token": token,
                "body": body,
                "raw": raw.decode("utf-8", "replace"),
                "ip": ip,
                "at": datetime.datetime.now(datetime.timezone.utc),
            }
        _LOGGER.info(
            "Unknown trap %s reported from %s; offering it under "
            "Settings > Devices & Services (Discovered).",
            trap_id,
            ip or "?",
        )
        discovery_flow.async_create_flow(
            self.hass,
            DOMAIN,
            context={"source": SOURCE_INTEGRATION_DISCOVERY},
            data={"trap_id": trap_id, "token": token, "ip": ip},
        )

    async def _handle_other(self, request: web.Request) -> web.Response:
        raw = await request.read()
        _LOGGER.warning(
            "Unexpected request %s %s from %s, answered 404. Body: %s",
            request.method,
            request.path_qs,
            request.remote or "?",
            _summary(raw),
        )
        upstream = await self._maybe_forward(request, raw)
        if upstream is not None:
            return upstream
        return web.json_response({"detail": "not found"}, status=404)

    # ---------------------------------------------------------------- update
    async def _store_update(
        self,
        trap_id: str,
        body: dict[str, Any],
        raw: str = "",
        ip: str = "",
        now: datetime.datetime | None = None,
    ) -> None:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        self.data[trap_id] = {"data": body, "raw": raw, "last_seen": now}
        self._update_count(trap_id, body, raw, now)
        if ip:
            # Remembered so a re-authenticating trap can be recognised by its
            # (fixed) address even when its serial is not configured.
            self._counts[trap_id]["last_ip"] = ip
        # Always persist: last report time and body change every report.
        await self._store.async_save(self._counts)
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(trap_id))

    @callback
    def _update_count(
        self, trap_id: str, body: dict[str, Any], raw: str, now: datetime.datetime
    ) -> None:
        """Detect a new catch, keep a local running total, and record times.

        fw 2.0.17 never increments total_kills_reported (it stays 0), so the
        trap's own total is useless. Instead we watch kills_present: a NEW catch
        is a report where kills_present is 1 and the previous known value was not
        1. Repeated daily reports of the same un-emptied catch therefore count
        once, and emptying the trap (kills_present back to 0) re-arms detection.

        total_kills, last_kill_date and last_report_date are kept here and in the
        store, so they survive restarts (the trap itself never sends them).
        """
        entry = self._counts.setdefault(
            trap_id,
            {"count": 0, "last_present": None, "last_kill_date": None,
             "last_report_date": None, "last_body": None},
        )
        entry["last_report_date"] = now.isoformat()
        entry["last_body"] = body

        present = _as_float(body.get("kills_present"))
        if present is None:
            return
        present = 1 if present > 0 else 0
        last_present = entry.get("last_present")
        entry["last_present"] = present

        if present == 0 and last_present == 1:
            _LOGGER.info("Trap %s reports it has been emptied.", trap_id)

        if present == 1 and last_present != 1:
            entry["count"] = int(entry.get("count", 0)) + 1
            entry["last_kill_date"] = now.isoformat()
            self._fire_catch(trap_id, body, raw, entry["count"])

    @callback
    def _fire_catch(self, trap_id, body, raw, count) -> None:
        name = self.traps.get(trap_id, {}).get("name") or f"Victor trap {trap_id}"
        self.hass.bus.async_fire(
            EVENT_CATCH,
            {
                "trap_id": trap_id,
                "name": name,
                "total_kills": count,
                "report": body,
                "raw": raw,
            },
        )
        _LOGGER.info("New catch on trap %s (%s); local total now %s", trap_id, name, count)

    @callback
    def refresh(self, trap_id: str) -> None:
        """Re-evaluate derived state (e.g. online) without a new report."""
        async_dispatcher_send(self.hass, SIGNAL_UPDATE.format(trap_id))

    # --------------------------------------------------------------- forward
    async def _maybe_forward(self, request: web.Request, raw: bytes) -> web.Response | None:
        if not self.forward:
            return None
        try:
            ip = await self._resolve_upstream()
            session = async_get_clientsession(self.hass)
            headers = {
                k: v
                for k, v in request.headers.items()
                if k.lower() not in ("host", "content-length")
            }
            headers["Host"] = "www.victorsmartkill.com"
            url = f"https://{ip}{request.rel_url}"
            async with session.request(
                request.method,
                url,
                data=raw or None,
                headers=headers,
                # Connect to the resolved IP (to bypass the local DNS rewrite)
                # but verify the certificate against the real host name.
                server_hostname="www.victorsmartkill.com",
            ) as resp:
                content = await resp.read()
                return web.Response(
                    body=content,
                    status=resp.status,
                    content_type=resp.content_type,
                )
        except Exception as exc:  # pragma: no cover - best effort
            _LOGGER.warning("Forwarding to the cloud failed: %s", exc)
            return None

    async def _resolve_upstream(self) -> str:
        if self._upstream_ip is None:
            self._upstream_ip = await self.hass.async_add_executor_job(
                _resolve_via, "1.1.1.1", "www.victorsmartkill.com"
            )
        return self._upstream_ip

    # ------------------------------------------------------------------ cert
    def _ensure_cert(self) -> tuple[str, str]:
        cert_dir = Path(self.hass.config.path(CERT_DIR_NAME))
        cert_dir.mkdir(parents=True, exist_ok=True)
        cert_file = cert_dir / CERT_FILE
        key_file = cert_dir / KEY_FILE
        if cert_file.exists() and key_file.exists():
            return str(cert_file), str(key_file)

        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.x509.oid import NameOID

        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name(
            [x509.NameAttribute(NameOID.COMMON_NAME, TRAP_HOSTNAMES[0])]
        )
        san = x509.SubjectAlternativeName([x509.DNSName(h) for h in TRAP_HOSTNAMES])
        now = datetime.datetime.now(datetime.timezone.utc)
        cert = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=3650))
            .add_extension(san, critical=False)
            .sign(key, hashes.SHA256())
        )
        key_file.write_bytes(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.TraditionalOpenSSL,
                serialization.NoEncryption(),
            )
        )
        cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        _LOGGER.info("Generated self-signed certificate in %s", cert_dir)
        return str(cert_file), str(key_file)


# ----------------------------------------------------------------- helpers
def _bearer(auth: str) -> str:
    return auth.split(" ", 1)[-1].strip() if auth else ""


def _summary(raw: bytes) -> str:
    """Short, log-safe view of a request body (passwords/tokens masked)."""
    if not raw:
        return "(empty)"
    body = _parse_json(raw)
    if body is not None:
        masked = {
            k: ("***" if any(w in k.lower() for w in ("pass", "token")) else v)
            for k, v in body.items()
        }
        return json.dumps(masked, ensure_ascii=False)[:300]
    text = raw[:200].decode("utf-8", "replace")
    if "pass" in text.lower():
        return f"({len(raw)} bytes, not shown: may contain a password)"
    return repr(text)


def _norm_serial(value: Any) -> str:
    return str(value).strip().upper() if value else ""


def _auth_username(raw: bytes, content_type: str) -> str:
    """Username from a token-auth request, sent as JSON or as a form."""
    body = _parse_json(raw)
    if body is not None:
        return str(body.get("username") or "")
    if "form" in (content_type or ""):
        values = parse_qs(raw.decode("utf-8", "replace")).get("username")
        if values:
            return values[0]
    return ""


def _as_float(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_dt(value: Any) -> datetime.datetime | None:
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def _parse_json(raw: bytes) -> dict[str, Any] | None:
    try:
        value = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, UnicodeDecodeError):
        return None
    return value if isinstance(value, dict) else None


def _cloud_reply(trap_id: str, body: dict[str, Any] | None) -> dict[str, Any]:
    seq = 0
    if body is not None:
        try:
            seq = int(body.get("sequence_number", 0))
        except (TypeError, ValueError):
            seq = 0
    return {
        "trap_id": trap_id,
        "sequence_number": seq,
        "do_upgrade": False,
        "upgrade_host": "",
        "upgrade_path": "",
        "upgrade_tls": False,
    }


def _resolve_via(dns_server: str, name: str) -> str:
    """Resolve an A record against a public DNS, bypassing a local override."""
    try:
        ipaddress.ip_address(name)
        return name
    except ValueError:
        pass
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
        rtype, _rc, _ttl, rdlen = struct.unpack(">HHIH", data[i : i + 10])
        i += 10
        if rtype == 1 and rdlen == 4:
            return socket.inet_ntoa(data[i : i + 4])
        i += rdlen
    raise RuntimeError(f"no IP found for {name}")
