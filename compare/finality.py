#!/usr/bin/env python3
"""
Check that a decided status of item 8 of openid/authzen#795 stays the same at
every later snapshot of the register (README.md, "Items 8 and 9").

Item 9 asks shared vectors to check that whatever is decided for an attempt
at one snapshot is the same at every later snapshot. This script applies that
check to the status of the obligation of item 8, not to the result of the
attempt of item 9 (success, failure, confirmed as not executed): the reports
that it reads carry the status of the obligation only. The two are not the
same: a receipt with `unknown` registered in time makes the obligation
fulfilled, while the attempt stays without a decided state under item 9.

Usage (from the root of this repository):

    python3 -I compare/finality.py

It reads the expected reports scenarios/receipt/*.expected, written by hand
and checked against the evaluator by the workflow. A file is named
<register>__<attempt>__p<k>.expected, for the snapshot pk of the register
(MAPPING_RECEIPT.md, decision 7). The status is the text after " : " in the
one line that starts with "TERM 1 MUST pep register_receipt DEADLINE "; a
report without such a line is a snapshot whose trace was rejected (a decrease
of time), printed as "rejected" and left out of the comparison.

Once the status of an attempt is FULFILLED or BREACHED ..., it must be the
same text at every later snapshot that is not rejected. PENDING is not a
decided status.

Prints one line per attempt, "<register> <attempt>: p1 <status>; p2 ...",
and a last line "<N> attempts, <M> snapshots, <C> changes of a decided
status". Exit codes: 0 no change, 1 a decided status changes, 2 an input
that is not of the expected form (a file name, more than one TERM line, a
TERM line without " : ", or snapshots of an attempt that do not follow one
another).
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "scenarios" / "receipt"

NAME_RE = re.compile(r"^(?P<reg>[a-z0-9-]+)__(?P<att>[A-Z][A-Z0-9]*)__p(?P<k>[1-9][0-9]*)\.expected$")
TERM_PREFIX = "TERM 1 MUST pep register_receipt DEADLINE "
REJECTED = "rejected"


class BadForm(Exception):
    pass


def status_of(path: Path) -> str:
    lines = [l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith(TERM_PREFIX)]
    if len(lines) > 1:
        raise BadForm(f"{path.name}: {len(lines)} lines start with {TERM_PREFIX!r}")
    if not lines:
        return REJECTED
    head, sep, status = lines[0].partition(" : ")
    if not sep or not status:
        raise BadForm(f"{path.name}: no status after ' : ' in {lines[0]!r}")
    return status


def decided(status: str) -> bool:
    return status == "FULFILLED" or status.startswith("BREACHED ")


def read(folder: Path) -> dict:
    attempts = {}
    for path in sorted(folder.glob("*.expected")):
        m = NAME_RE.fullmatch(path.name)
        if not m:
            raise BadForm(f"{path.name}: not a name <register>__<attempt>__p<k>.expected")
        key = (m["reg"], m["att"])
        attempts.setdefault(key, {})[int(m["k"])] = status_of(path)
    for (reg, att), snaps in attempts.items():
        ks = sorted(snaps)
        if ks != list(range(ks[0], ks[0] + len(ks))):
            raise BadForm(f"{reg} {att}: the snapshots {', '.join(f'p{k}' for k in ks)} do not follow one another")
    return attempts


def main(argv=None) -> int:
    try:
        attempts = read(REPORTS)
    except (BadForm, OSError, UnicodeDecodeError) as e:
        print(f"finality: {e}", file=sys.stderr)
        return 2
    changes = snapshots = 0
    for (reg, att), snaps in sorted(attempts.items()):
        first = None
        for k in sorted(snaps):
            status = snaps[k]
            snapshots += 1
            if status == REJECTED:
                continue
            if first is None:
                if decided(status):
                    first = (k, status)
            elif status != first[1]:
                changes += 1
                print(f"finality: {reg} {att}: {first[1]} at p{first[0]}, {status} at p{k}", file=sys.stderr)
        print(f"{reg} {att}: " + "; ".join(f"p{k} {snaps[k]}" for k in sorted(snaps)))
    print(f"{len(attempts)} attempts, {snapshots} snapshots, {changes} changes of a decided status")
    return 1 if changes else 0


if __name__ == "__main__":
    sys.exit(main())
