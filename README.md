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

<img width="687" height="889" alt="image" src="https://github.com/user-attachments/assets/6c85ec5a-ea73-4e76-8cb6-0a9618b89b90" />

## Installation

### HACS (recommended)

1. Open **HACS** in Home Assistant (or the Marketplace) and search for
   **Victor Smart-Kill Local**.
2. Open it, click **Download**, then restart Home Assistant.
3. Settings → Devices & Services → **Add Integration** → "Victor Smart-Kill
   Local", and add each trap with its ID and token (see below). A trap that
   already reports to Home Assistant may also show up as **Discovered**.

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

1. **Each trap's ID and token.** Capture them first with the token guide
   ([docs/token-capture.md](docs/token-capture.md)) while the cloud is still
   up. The ID is the number in the report URL; the token is the value after
   `token ` in the Authorization header.
2. **A DNS override** mapping `www.victorsmartkill.com` to your Home Assistant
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
3. **Port 443 free** on the Home Assistant host. If an SSL proxy add-on uses
   it, change its port or the integration's port.

## Adding the traps

After installing (HACS or manual) and restarting:

1. Settings → Devices & Services → Add Integration → "Victor Smart-Kill
   Local".
2. Enter the trap ID and token. Leave the port at 443 and forwarding off.
   Repeat for each trap.

If you were running the capture script (`victor_capture.py`), stop it first —
both cannot listen on port 443 at the same time:

    pkill -f victor_capture

Keep the DNS override in place. It now points the traps at the integration.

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

1. Capture each trap's token first (see [docs/token-capture.md](docs/token-capture.md))
   while the cloud is up.
2. Note each trap's exact name in the old integration (e.g. "Musfälla Kök").
3. Remove the old "Victor Smart-Kill" integration (Settings → Devices &
   Services), which frees its entity_ids.
4. Install this integration and add each trap, giving it the **exact same
   name** as before. Same device name + same entity names ⇒ same entity_ids,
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

- The exact JSON a *real* catch sends has not been observed yet. The
  integration keys off `kills_present` and `total_kills_reported`, not
  `activity_type`, so it should work regardless. When you get a real catch,
  check the HA log (`custom_components.victor_local`) for the posted body and
  open an issue if a field differs.
- **Forwarding** (options) sends each report on to the real Victor cloud too,
  so the app and the old integration keep working in parallel. Only useful
  until the cloud is shut down. It resolves the cloud IP via 1.1.1.1 to avoid
  looping back through your own DNS override.
- A trap re-authenticating (`/api-token-auth/`) cannot be issued a new token
  locally, because the token is tied to the firmware. fw 2.x traps reuse their
  stored token, so this is rare. If it ever happens, re-capture the token
  while the cloud is still up — do this now as insurance.
- The server does not restart by itself if Home Assistant restarts mid-report;
  it is started by the integration, so a normal HA restart brings it back up.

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
    tools/victor_capture.py                  capture tokens before the cloud dies
    tools/simulate_trap.py                   test tool (no trap needed)
    docs/token-capture.md                    step-by-step token capture guide
    hacs.json, info.md, LICENSE              packaging for HACS / GitHub

## Credits

Protocol and entity layout follow the original cloud integration,
[toreamun/victorsmartkill-homeassistant](https://github.com/toreamun/victorsmartkill-homeassistant),
and the local-capture approach described by the community. This project is an
independent, local-only reimplementation.
