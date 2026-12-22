# Victor Smart-Kill Local — Home Assistant integration

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)
[![Validate](https://github.com/Wergilius/victor-smart-kill-local/actions/workflows/validate.yml/badge.svg)](https://github.com/Wergilius/victor-smart-kill-local/actions/workflows/validate.yml)
[![GitHub release](https://img.shields.io/github/v/release/Wergilius/victor-smart-kill-local)](https://github.com/Wergilius/victor-smart-kill-local/releases)

A fully local replacement for the Victor Smart-Kill cloud. The traps keep
reporting exactly as they do today, but to Home Assistant instead of the
cloud. No account, no internet, nothing to shut down.

Tested with firmware 2.0.17 (ESP8266 "WEMT" board).

> **Unofficial project.** Not affiliated with, authorized, or endorsed by
> Victor or Woodstream Corp. "Victor" and "Smart-Kill" are trademarks of their
> respective owners. Use at your own risk: it redirects the trap's cloud
> traffic to your own server, which is outside the manufacturer's intended use.

<img width="984" height="893" alt="image" src="https://github.com/user-attachments/assets/e9d2e64c-4c9d-44a2-8173-fc83a72e7edf" />

## Installation

### HACS (recommended)

1. Open **HACS** in Home Assistant (or the Marketplace) and search for
   **Victor Smart-Kill Local**.
2. Open it, click **Download**, then restart Home Assistant.
3. Settings → Devices & Services → **Add Integration** → "Victor Smart-Kill
   Local" → **Start the local server**. Each trap then shows up as
   **Discovered** after its next report (see [Adding the traps](#adding-the-traps)).

### HACS custom repository (fallback)

If the integration does not show up in the search yet (for example on an
older HACS):

1. In HACS, open the three-dot menu → **Custom repositories**.
2. Add `https://github.com/Wergilius/victor-smart-kill-local` with category
   **Integration**, then continue with step 2 above.

### Manual

Copy `custom_components/victor_local/` into your Home Assistant
`config/custom_components/` folder and restart.

## How it works

The trap posts its status to `https://www.victorsmartkill.com/traps/<id>/history/`
with an `Authorization: token <...>` header, roughly once a day and whenever
something happens. This integration:

- runs its own HTTPS server on port 443 inside Home Assistant (self-signed
  certificate, generated automatically — the trap does not check it),
- answers in the same shape the cloud does, always `do_upgrade: false` so the
  trap never tries to update,
- updates entities from the posted JSON,
- forwards nothing to the cloud by default (optional toggle for testing).

You point the traps at Home Assistant with a DNS override (see the token
capture guide), the same override you already used to capture the tokens.

## Prerequisites

1. **A DNS override** mapping `www.victorsmartkill.com` to your Home Assistant
   IP, then point the traps at that DNS. Any of these work:
   - **Dnsmasq** (recommended if you only need DNS — lightweight, does nothing
     else). The Home Assistant "Dnsmasq" add-on takes:

         hosts:
           - host: "www.victorsmartkill.com"
             ip: "192.168.50.50"

     or, in a plain `dnsmasq.conf`:

         address=/www.victorsmartkill.com/192.168.50.50

   - **AdGuard Home** or **Pi-hole** — if you already run one for ad blocking,
     add a DNS rewrite there.
   - A **router** that supports custom DNS records.
2. **Port 443 free** on the Home Assistant host. If an SSL proxy add-on uses
   it, change its port or the integration's port.

You do not need to capture the tokens first: a trap sends its token with every
report, and the integration reads it from there when you add the trap. The
token guide ([docs/token-capture.md](docs/token-capture.md)) is still useful
if you want a copy before the Victor cloud shuts down, or to add a trap by
hand.

## Adding the traps

After installing (HACS or manual) and restarting:

1. Settings → Devices & Services → **Add Integration** → "Victor Smart-Kill
   Local" → **Start the local server**. Leave the port at 443 and forwarding
   off. The server now listens for trap reports.
2. Wait for each trap to report. Traps report about once a day; a short press
   on the trap's Wi-Fi button may make it report sooner.
3. The trap appears under Settings → Devices & Services as **Discovered**, with
   its ID and token read from the report. Click **Add** and give it a name (and
   its serial number, if you have it). Nothing is added without your
   confirmation.

If you already have a trap's ID and token, you can also add it straight away:
Add Integration → "Victor Smart-Kill Local" → **Add a trap with its token**.
Installations from before 2026.12.6 have no server entry and keep working as
they are; the server then starts with the first trap.

If you were running the capture script (`victor_capture.py`), stop it first —
both cannot listen on port 443 at the same time:

    pkill -f victor_capture

Keep the DNS override in place. It now points the traps at the integration.

## Keeping a copy of the tokens

A trap's token is tied to its firmware and cannot be generated again. Keep a
copy, for example in a password manager:

1. Developer tools → Actions → **Show trap tokens**
   (`victor_local.show_tokens`) → **Perform action**.
2. The response lists every configured trap with its name, ID, serial and
   token.

Only administrators can run this action, and the tokens are never written to
the log. The diagnostics download (Settings → Devices & Services → Victor
Smart-Kill Local → ⋮ → Download diagnostics) shows the trap's settings, last
report and counters with the token redacted, so it is safe to attach to an
issue.

## Serial number and re-authentication

After a Wi-Fi change or a reset, a trap may log in again before it reports. It
sends its serial number and expects its own, original token back; it checks the
token against the value stored in its firmware, so a new token cannot be made
up.

The integration only hands a token to a request that comes **from that trap's
own address**: the address it last reported from, or an address you entered in
the trap's options. A request from any other address is refused, so no other
device on your network can obtain a token by asking for it. Among traps at the
same address the serial number decides; a serial seen from a trap's own address
is remembered.

Under Settings → Devices & Services → Victor Smart-Kill Local → the trap →
Configure you can set:

- **Serial number** (from the sticker under the trap or from the Victor app).
- **Trap IP address** — only needed when the trap's address changes before it
  reports again, for example when you move it to another Wi-Fi network. Give the
  trap a fixed DHCP address on the new network and enter it here before the
  change. If a re-authentication is refused, the log says from which address.

## New traps are found automatically

When an unconfigured trap reports, it appears under Settings → Devices &
Services as **Discovered**, with its ID and token already read from the report.
Click Add, give it a name (and serial number), done. This needs the local
server to be running: either the server entry or at least one trap. It also
only works if the trap reports with its stored token; a trap that insists on
logging in first cannot be answered without its token.

## Changing a trap's Wi-Fi (no app needed)

Home Assistant can do what the app did, using the Wi-Fi on the Home Assistant
host (for example a Raspberry Pi that is connected by cable):

1. Hold the trap's Wi-Fi button until the blue LED flashes (on fw 2.0.17 this
   works at any time, not only while inserting the batteries). The trap now
   creates a network called `VICTOR-XXXXXX`.
2. Settings → System → Network → Wi-Fi (wlan0): connect to `VICTOR-XXXXXX`.
3. Developer tools → Actions → **Set trap Wi-Fi** (`victor_local.provision`):
   enter the 2.4 GHz network name and password. Leave *Server host name* as
   `www.victorsmartkill.com` unless your DNS rewrite uses another name ending
   in `.victorsmartkill.com`.
4. Disconnect wlan0 and turn off its auto-connect, so Home Assistant does not
   jump back onto a trap network on the next attempt.

What to expect:

- A reply of `http 204` means the trap accepted the settings. The trap then
  switches off its setup network (wlan0 shows red) and reboots onto your Wi-Fi.
- It often does not report straight after the change; the first report can
  wait until its next scheduled check-in (up to about a day). No immediate
  report is not a failure. Retry only if it never reports.
- The response also shows whether the trap could see the network you entered.
- There is no way to read the current settings back from the trap. Your
  router's client list shows which network each trap is on, and each trap has
  an **ip address** diagnostic sensor with the address it last reported from.
- Joining is occasionally flaky (the Victor app behaves the same). It helps to
  use a 2.4 GHz-only network with WPA2-Personal (not WPA3, PMF optional). A
  guest/IoT network works if it is allowed to reach Home Assistant.
- Your home network must not use 192.168.1.x, which is the trap's own setup
  network.

## Troubleshooting missed reports

Turn on info logging for the integration (`configuration.yaml`):

```yaml
logger:
  default: warning
  logs:
    custom_components.victor_local: info
```

Then every contact from a trap is logged (search the full log for
`victor_local`, or run `ha core logs | grep victor_local` in a terminal):

- `Report from trap ... token ok, activity_type=..., kills_present=..., battery=...` — a report was received and accepted.
- `New catch on trap ...` / `... reports it has been emptied` — catch state changed.
- `Trap ... re-authenticated from ...` — the trap logged in again and got its token.
- Warnings for a wrong token, a report that could not be read, an unexpected request, or a re-authentication that matched no trap.

Total kills, last kill date, last report date and IP address stay visible while a
trap is offline; the measurements (battery, signal, capture) go unavailable.

A catch the trap never reported (for example found on a visual check after a
lost report) can be counted with the trap's **add catch** button. It raises
total kills and sets last kill date to now, without firing the catch event, so
notification automations stay quiet. **reset total kills** sets it back to 0.

A report the trap sends while Home Assistant is restarting is lost — the trap
cannot connect and does not queue it. If a report seems missing, compare with
your DNS server's log: each attempt starts with the trap looking up
`www.victorsmartkill.com`. A lookup without a matching report means the trap
could not reach Home Assistant; no lookup at all means it never got onto the
Wi-Fi.

## Entities per trap

Entity names and ids mirror the cloud integration
(toreamun/victorsmartkill-homeassistant) so this can replace it (see Migration).

Matching the cloud integration (entity_id suffix in brackets):

- **capture** (binary, occupancy) — on while the last report had
  `kills_present > 0`. The trap only reports about once a day, so after you
  empty a trap this stays on until its next report clears it.
- **total kills** (`_total_kills`) — counted locally. **fw 2.0.17 never
  increments the trap's own `total_kills_reported` (it always sends 0)**, which
  is why the Victor app and the cloud integration never showed a total here.
  This counts a new catch each time `kills_present` goes from 0 (or unknown) to
  1, so repeated daily reports of the same un-emptied catch count once. Saved to
  disk; survives restarts. Zero it with the trap's **reset total kills** button.
- **battery level**, **wireless network rssi**, **temperature** (diagnostic;
  temperature always reads 0 on fw 2.0.17).
- **last kill date** — set locally when a catch is detected (or with the
  **add catch** button); survives restarts.
- **last report date** — time of the most recent report; survives restarts.
  Its attributes hold the fields of that report (activity type, kills present,
  error code, firmware, and so on).

Extra entities not in the cloud integration:

- **online** (connectivity, diagnostic) — off after ~30 h without a report
  (configurable in the integration's options). Has an `ip_address` attribute.
  When the trap passes that threshold, its live readings (capture, battery,
  rssi, temperature, error) go **unavailable**, like other integrations when a
  device is unreachable, so offline-device templates and dashboards pick it up.
- **error** (problem, diagnostic) — on when `error_code` is non-zero.
- **ip address** (diagnostic) — the address the trap last reported from.
  Matches the router's client list and is the address to use in the **Trap IP
  address** option.
- **reset total kills** (button, configuration) — zero the local counter.
- **add catch** (button, configuration) — add one to total kills and set last
  kill date to now, for a catch the trap missed or that arrived while Home
  Assistant was down. It does not fire an event, so catch automations are not
  triggered.

These stay available while the trap is offline, so the history you need is
still visible: online, total kills, last kill date, last report date, ip
address and both buttons.

The cloud integration's `kills_present`, `total_escapes` and `total_retreats`
sensors are intentionally omitted: a local fw 2.x trap never sends stable data
for them.

## Migration from the cloud integration (drop-in)

This integration derives the same entity_ids the cloud integration used, so
existing dashboards and automations keep working — except for the four sensors
listed above that are intentionally dropped. For the ids to line up:

1. Note each trap's exact name in the old integration (e.g. "Musfälla Kök").
2. Remove the old "Victor Smart-Kill" integration (Settings → Devices &
   Services), which frees its entity_ids.
3. Install this integration, start the local server, and add each trap when
   it shows up as Discovered, giving it the **exact same name** as before. Same device name + same entity names ⇒ same entity_ids,
   and the recorder history (stored per entity_id) continues.

The old and new can also run side by side if you give the traps different
names here — then the ids differ and nothing is reused.

## Testing without a trap

Use `tools/simulate_trap.py` from any PC on the network. It posts the same
request a trap would, so the entities react:

    # normal status report (takes nothing, counter unchanged)
    python3 tools/simulate_trap.py --host <HA_IP> --id <TRAP_ID> --token <TOKEN> --status

    # a catch: kills_present=1 -> capture on, total kills +1, last kill date set
    python3 tools/simulate_trap.py --host <HA_IP> --id <TRAP_ID> --token <TOKEN> --catch

    # empty it: kills_present=0 -> Catch off, counter unchanged
    python3 tools/simulate_trap.py --host <HA_IP> --id <TRAP_ID> --token <TOKEN> --status

To see a second catch counted, send --catch, then --status (empty), then
--catch again. Two --catch in a row count once, exactly as a real trap
reporting the same un-emptied body twice would. There is no safe way to
trigger a real catch on the hardware, and you do not need one — the trap only
ever sends JSON, and this exercises that exact path.

## Notes and limits

- **Forwarding** (options) sends each report on to the real Victor cloud too,
  so the app and the old integration keep working in parallel. Only useful
  until the cloud is shut down 1/1-2027. It resolves the cloud IP via 1.1.1.1 to avoid
  looping back through your own DNS override.
- When a trap re-authenticates (`/api-token-auth/`), the integration answers
  with the token you configured, but only if the request comes from that
  trap's known address (see "Serial number and re-authentication"). A token
  cannot be generated, so keep a copy of each trap's token somewhere safe
  (see "Keeping a copy of the tokens").
- The server runs inside Home Assistant and starts with the integration, so it
  comes back by itself after a restart. A report that arrives while Home
  Assistant is restarting is lost; the trap does not retry until its next
  scheduled report (about a day later).

## Icon

The integration ships its own brand images in
`custom_components/victor_local/brand/`: `icon.png` (256×256) and `icon@2x.png`
(512×512), plus a landscape `logo.png` (512×256) and `logo@2x.png` (1024×512)
shown in place of the icon where Home Assistant uses a wide logo. HA 2026.3+
serves local brand images automatically — no submission to the
home-assistant/brands repository and no manifest change — and they take
precedence over the brands CDN. The artwork is an original mouse design, not
Victor's logo; replace the files to use your own.

## Files

    custom_components/victor_local/          the integration
    custom_components/victor_local/brand/    icon + icon@2x + logo + logo@2x
    .github/workflows/                       validation, and the release zip
    tools/victor_capture.py                  capture tokens before the cloud dies
    tools/simulate_trap.py                   test tool (no trap needed)
    docs/token-capture.md                    step-by-step token capture guide
    hacs.json, info.md, LICENSE              packaging for HACS / GitHub

## Credits

Protocol and entity layout follow the original cloud integration,
[toreamun/victorsmartkill-homeassistant](https://github.com/toreamun/victorsmartkill-homeassistant),
and the local-capture approach described by the community. This project is an
independent, local-only reimplementation.
