#!/usr/bin/env python3
"""
simulate_trap.py - send fake trap reports to the local integration, so you can
test the entities without touching a real trap.

It posts exactly what a trap posts: POST /traps/<id>/history/ with an
Authorization: token <...> header and a JSON body. The integration cannot tell
it apart from the real trap.

Examples
  # a normal status report (battery 54, nothing caught)
  python3 simulate_trap.py --host 192.168.50.50 --id 276176 \
      --token aa00...53f8 --status

  # simulate a catch: kills_present=1 and total_kills bumped
  python3 simulate_trap.py --host 192.168.50.50 --id 276176 \
      --token aa00...53f8 --catch --total 1

  # clear it again (trap reports the body removed)
  python3 simulate_trap.py --host 192.168.50.50 --id 276176 \
      --token aa00...53f8 --status --total 1

Note: the exact JSON a real catch sends is not yet known. This uses the fields
seen in real status reports, with kills_present and total_kills_reported set.
The integration keys off those two fields, so this exercises the real path.
"""
import argparse
import json
import ssl
import sys
import urllib.request


def build_body(args):
    present = 1 if args.catch else 0
    return {
        "trap": f"https://www.victorsmartkill.com/traps/{args.id}/",
        "sequence_number": str(args.seq),
        "activity_type": str(args.activity if args.activity is not None
                             else (1 if args.catch else 0)),
        "kills_present": str(present),
        "total_kills_reported": str(args.total),
        "battery_level": str(args.battery),
        "wireless_network_rssi": str(args.rssi),
        "firmware_version_string": "2.0.17",
        "temperature": "0",
        "board_type": "WEMT",
        "error_code": str(args.error),
    }


def main():
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--host", required=True, help="Home Assistant IP or hostname")
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--id", required=True, help="trap id")
    ap.add_argument("--token", required=True)
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--status", action="store_true", help="normal status report")
    mode.add_argument("--catch", action="store_true", help="report kills_present=1")
    ap.add_argument("--total", type=int, default=0, help="total_kills_reported")
    ap.add_argument("--battery", type=int, default=54)
    ap.add_argument("--rssi", type=int, default=-61)
    ap.add_argument("--seq", type=int, default=999)
    ap.add_argument("--error", type=int, default=0)
    ap.add_argument("--activity", type=int, help="override activity_type")
    args = ap.parse_args()

    body = json.dumps(build_body(args)).encode()
    url = f"https://{args.host}:{args.port}/traps/{args.id}/history/"
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"token {args.token}",
            "Host": "www.victorsmartkill.com",
        },
    )
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # self-signed, like the real trap

    try:
        with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
            print(f"HTTP {resp.status}")
            print(resp.read().decode("utf-8", "replace"))
    except Exception as exc:
        print(f"Request failed: {exc}", file=sys.stderr)
        sys.exit(1)

    print("\nSent body:")
    print(json.dumps(json.loads(body), indent=2))


if __name__ == "__main__":
    main()
