# Victor Smart-Kill Local

A fully local Home Assistant integration for Victor Smart-Kill mouse traps
(firmware 2.x). The traps keep reporting exactly as they do today, but to Home
Assistant instead of the Victor cloud — no account, no internet, nothing to
shut down.

It is a drop-in replacement for the cloud integration: entity names and ids
match, so existing dashboards and automations keep working.

## What you need first

- A **DNS override** (Dnsmasq, AdGuard Home, Pi-hole, or router) pointing
  `www.victorsmartkill.com` at your Home Assistant.
- **Port 443 free** on the Home Assistant host.

Then add the integration and choose **Start the local server**. Each trap
shows up as Discovered after its next report, with its token read from the
report. Keep a copy of the tokens with the **Show trap tokens** action.

## Entities per trap

capture, total kills, battery level, wireless network rssi, temperature,
last kill date, last report date, online, error, ip address, and two buttons:
reset total kills and add catch.

See the full README for setup, migration, and testing.

---

*Unofficial. Not affiliated with or endorsed by Victor or Woodstream Corp.
"Victor" and "Smart-Kill" are trademarks of their respective owners.*
