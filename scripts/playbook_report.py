"""C8 report: playbook coverage per label, and a live check of every cited URL.

    python scripts/playbook_report.py coverage            # 29-label x audience matrix
    python scripts/playbook_report.py show financial_fraud/upi [--money yes|no]
    python scripts/playbook_report.py urls                # fetch every source URL

`urls` is the re-verification step before the freeze (roadmap step 28.5):
official pages move. Sources marked search_listing could not be fetched by
script on 2026-12-07 (bot block / timeout) and need one look in a browser.
"""

from __future__ import annotations

import argparse
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.schemas.facts import TextFacts  # noqa: E402
from app.services import playbooks as P  # noqa: E402


def cmd_coverage(_args) -> None:
    pb = P.default()
    print(f"{len(pb.steps)} steps, {len(pb.sources)} sources\n")
    print(f"{'label':52s} {'citizen':>12s} {'cyber_cell':>12s}   (definite / incl. conditional)")
    for label, row in P.coverage(pb).items():
        print(f"{label:52s} {row['citizen_definite']:>5d} / {row['citizen']:<4d} "
              f"{row['cyber_cell_definite']:>5d} / {row['cyber_cell']:<4d}")
    print("\nsteps per source authority:")
    for auth, n in Counter(pb.sources[s.source].authority for s in pb.steps).most_common():
        print(f"  {n:3d}  {auth}")
    print("\nsources by verification:")
    for how, n in Counter(s.verified_how for s in pb.sources.values()).items():
        print(f"  {n:3d}  {how}")


def cmd_show(args) -> None:
    money = {"yes": True, "no": False, None: None}[args.money]
    facts = TextFacts(money_lost=money)
    for aud, steps in P.plan(args.label, facts).items():
        print(f"\n== {aud}")
        for s in steps:
            cond = f" ({s.condition})" if s.conditional else ""
            print(f"[{s.phase}] {s.id}{cond}\n  {s.text}\n  -- {s.authority}: {s.cite}\n     {s.url}")


def _fetch(url: str) -> tuple[str, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            body = r.read(200_000).decode("utf-8", "ignore")
            m = re.search(r"<title[^>]*>(.*?)</title>", body, re.I | re.S)
            title = re.sub(r"\s+", " ", m.group(1)).strip() if m else "(no title / pdf)"
            return str(r.status), title[:90]
    except urllib.error.HTTPError as e:
        return str(e.code), ""
    except Exception as e:  # timeouts, TLS, DNS
        return "ERR", type(e).__name__


def cmd_urls(_args) -> None:
    pb = P.default()
    bad = 0
    for key, src in pb.sources.items():
        status, title = _fetch(src.url)
        ok = status.startswith("2")
        flag = "ok " if ok else "!! "
        bad += not ok
        print(f"{flag}{status:>4s} {key:32s} [{src.verified_how}] {title}")
    print(f"\n{bad} of {len(pb.sources)} URLs did not return 2xx - open those in a browser.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("coverage").set_defaults(fn=cmd_coverage)
    s = sub.add_parser("show")
    s.add_argument("label")
    s.add_argument("--money", choices=["yes", "no"])
    s.set_defaults(fn=cmd_show)
    sub.add_parser("urls").set_defaults(fn=cmd_urls)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
