VICTOR SMART-KILL (fw 2.x): CAPTURE YOUR TRAP TOKEN ON HOME ASSISTANT OS
=========================================================================

WHY
---
Victor is shutting down the Smart-Kill cloud (announced for end of 2026).
To run the traps locally later, you need each trap's device token. The trap
sends it in the Authorization header every time it reports. The trap does
not validate the server's TLS certificate, so a local logging proxy can
read it.

The proxy script (victor_capture.py) logs everything the trap sends and
forwards it unchanged to the real Victor cloud. The cloud, the Victor app
and the old HA integration keep working while you capture.

Do this BEFORE the cloud goes offline. If the trap ever asks for a new
token, only the cloud can issue it.

Tested with: M1 traps, firmware 2.0.17 (ESP8266 board), Home Assistant OS
on a Raspberry Pi, ASUS ZenWiFi router.

Throughout this guide, replace <HA_IP> with your Home Assistant IP address,
for example 192.168.50.50.


OVERVIEW
--------
  1. Run victor_capture.py on HA (port 443) in an SSH add-on.
  2. Run a DNS server on HA (Dnsmasq or AdGuard Home) and rewrite
     www.victorsmartkill.com to <HA_IP>.
  3. Make the traps use <HA_IP> as DNS (router DHCP setting).
  4. Power-cycle a trap. The token appears in the log and in
     victor_findings.json.


STEP 1 - RUN THE CAPTURE SCRIPT ON HA
-------------------------------------
1.1  Install the community add-on "Advanced SSH & Web Terminal".
     Do NOT use the basic "Terminal & SSH" add-on. The Advanced add-on
     uses host networking, which is required so the traps can reach
     port 443.

1.2  In the add-on Configuration tab, set a password or an SSH key (it
     is required for the add-on to start). Then add:

       packages:
         - python3
         - openssl

     Start the add-on and open the web UI.

1.3  Upload victor_capture.py to your config folder. You can use File
     editor, Studio Code Server or Samba share. Inside the add-on, the
     folder is /config or /homeassistant.

1.4  Start the script in the background so it survives closing the
     terminal:

       cd /config
       nohup python3 victor_capture.py --http-port 0 > victor_out.txt 2>&1 &
       tail -f victor_out.txt

     Ctrl+C stops "tail", not the script.

     Expected output:
       Upstream www.victorsmartkill.com -> <some AWS IP>
       Warning: could not resolve www.victorsmarthost.com ...  (harmless)
       Listening on 0.0.0.0:443 (HTTPS)

     The www.victorsmarthost.com warning
     can be ignored. That name does not resolve publicly, and fw 2.0.17
     traps use www.victorsmartkill.com.

     Note: the script does NOT restart automatically if the add-on or HA
     restarts. Check that it is running before you wake a trap:

       ps | grep victor_capture

     VERIFY FROM PC
       curl -k https://<HA_IP>/health

     You should get a 404 HTML page back. That response comes from the
     Victor cloud, which proves the request was forwarded. The script log
     should also show a ">>> ... GET .../health" line.

       - "Connection refused" or no log line: the add-on has no host
         networking, or port 443 is already in use (for example by the
         NGINX SSL proxy add-on).


STEP 2 - DNS REWRITE ON HOME ASSISTANT
--------------------------------------
Run ONE DNS server on HA and rewrite www.victorsmartkill.com to <HA_IP>.
Dnsmasq is the lightweight choice (DNS only); AdGuard Home works too if you
already run it for ad blocking. Use whichever you have - both listen on HA, so
<HA_IP> is the DNS address either way.

OPTION A - Dnsmasq (recommended, lightweight)
  A.1  Install and start the "Dnsmasq" add-on.
  A.2  In the add-on Configuration, add the host mapping (leave the default
       forwarders in place so normal DNS keeps working):
         hosts:
           - host: "www.victorsmartkill.com"
             ip: "<HA_IP>"
       Save and restart the add-on.
       (Equivalent in a plain dnsmasq.conf:
         address=/www.victorsmartkill.com/<HA_IP> )

OPTION B - AdGuard Home
  B.1  Install and start the "AdGuard Home" add-on.
  B.2  In the add-on Configuration tab, under Network, make sure the field
       next to "53/udp" actually contains the value 53. An empty field or a
       grey placeholder means the port is disabled. Save, then RESTART the
       add-on. Port changes only apply after a restart.
  B.3  In the AdGuard UI, go to Filters -> DNS rewrites and add:
         Domain: www.victorsmartkill.com
         Answer: <HA_IP>
  B.4  Under Settings -> DNS settings -> Access settings, leave
       "Allowed clients" EMPTY. If any clients are listed, AdGuard silently
       drops queries from everyone else, which looks like a timeout.

VERIFY (either option)
  On HA (in the SSH terminal):
    netstat -lun | grep ':53 '
      -> should show a listener on 0.0.0.0:53
    nslookup www.victorsmartkill.com <HA_IP>
      -> should answer <HA_IP>
  From a PC:
    nslookup www.victorsmartkill.com <HA_IP>
      -> should answer <HA_IP>

    - "connection refused": nothing is listening on port 53. For Dnsmasq,
      check the add-on actually started; for AdGuard, recheck the 53 port
      field (B.2) and the add-on log for "bind" / "address already in use".
    - Timeout from the PC but OK on HA: check that the PC is not on the
      guest Wi-Fi, which is isolated from the main network.
    - A public IP is returned: the rewrite is missing or misspelled. It
      must be exactly www.victorsmartkill.com.

  The nslookup with <HA_IP> queries the HA DNS directly, so it works
  regardless of how the router hands out DNS.


STEP 3 - POINT THE TRAPS AT HA'S DNS (ROUTER)
---------------------------------------------
ASUS stock firmware (ZenWiFi etc.) cannot add custom DNS records itself,
which is why the HA DNS server is needed. You can still choose which devices
use it.

Option A - Traps only (recommended)
  Go to LAN -> DHCP Server -> "Manually Assigned IP around the DHCP list".
  Add each trap with a fixed IP and DNS server <HA_IP>.

  Traps usually show up as ESP_xxxxxx or with an Espressif MAC address.
  They sleep most of the time, so check the offline clients too.

  The rest of your network is unaffected if HA goes down.

Option B - Whole network
  On the same page, under "DNS and WINS Server Setting":
    - DNS Server 1 = <HA_IP>
    - DNS Server 2 = empty
    - "Advertise router's IP in addition to user-specified DNS" = No
      (if the option exists)
  Revert this when you are done.

Other routers: add the same per-device or network DNS there instead.

  VERIFY FROM PC (Option B only)
    Reconnect the PC, then run:
      nslookup www.victorsmartkill.com
        -> should answer <HA_IP>
    With Option A, you verify in step 4 (the script log, or the AdGuard
    query log if you run AdGuard).


STEP 4 - WAKE THE TRAPS AND CAPTURE
-----------------------------------
4.1  Pull one battery from a trap, wait a few seconds and reinsert it.
     This forces a new DHCP lease, so the trap picks up the new DNS, and
     usually triggers a report. Do NOT hold the Wi-Fi button, which puts
     the trap into setup mode.

     If nothing happens, leave everything running. The trap reports
     roughly every 24 hours.

4.2  Watch the script log (tail -f /config/victor_out.txt). If you run
     AdGuard, its Query log also shows the trap asking for
     www.victorsmartkill.com and getting <HA_IP>. (Dnsmasq has no query log
     UI; the script log is the thing to watch.)

     A successful capture looks like this (token redacted):

       >>> 192.168.50.202 POST https://www.victorsmartkill.com/traps/276176/history/
           Authorization: token aa00................................53f8
           BODY: {"trap":".../traps/276176/","sequence_number":"463",
                  "activity_type":"0","kills_present":"0",
                  "total_kills_reported":"0","battery_level":"54",
                  "wireless_network_rssi":"-61",
                  "firmware_version_string":"2.0.17","temperature":"0",
                  "board_type":"WEMT","error_code":"0"}
       <<< 200 {"trap_id":"276176","sequence_number":463,"do_upgrade":false,
                "upgrade_host":"","upgrade_path":"","upgrade_tls":false}

     This is followed by a "FOUND for trap <id>" box. The trap ID and token are
     saved to /config/victor_findings.json.

     Observations:
       - activity_type 0 appears after a battery re-insert (power-on).
       - The trap reused its stored token and did NOT call
         /api-token-auth/, so no username or password was captured. The
         token is all you need.
       - The cloud reply format matters. A future local server must answer
         the same way, always with "do_upgrade": false.

4.3  Repeat for each trap.


TROUBLESHOOTING
---------------
Name resolves (nslookup returns <HA_IP>) but nothing in the script log
    The trap resolves the name but cannot connect. Check that the script
    is running and that port 443 is reachable (step 1 verify).

Script log shows "connection error" from the trap's IP
    The TLS handshake failed. Note the error text.

Script log shows "could not reach" the cloud
    Restart the script with --insecure-upstream.

Nothing happens at all after a power-cycle
    The trap is probably not using the HA DNS. Re-check the router setting
    (step 3), confirm nslookup from a PC returns <HA_IP>, then power-cycle
    the trap again. If you run AdGuard, its Query log tells you whether the
    trap asked at all.

Upstream IP changes between runs
    This is normal (AWS). The script resolves it at startup via 1.1.1.1.
    If outbound DNS is blocked, pass --upstream-ip <ip>.


CLEANUP AND SECURITY
--------------------
- Store each token outside HA, for example in a password manager. It
  cannot be retrieved once the cloud is gone.
- Never post tokens publicly. The token authenticates your trap.
- Stop the script:
    pkill -f victor_capture
- Revert router DNS settings if you used Option B. Remove the DNS rewrite
  (Dnsmasq host entry or AdGuard rewrite) if you will not run a local trap
  server. Keep it if you go on to the local integration - it needs the same
  rewrite.
- victor_findings.json and victor_traffic.log in /config contain secrets
  and are included in HA backups. Move or delete them when done.
