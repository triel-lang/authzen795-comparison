#!/usr/bin/env python3
"""
Translate the registers of registers/ into TRIEL scenarios of
specs/receipt_deadline.triel and specs/receipt_no_deadline.triel, by the
decisions of MAPPING_RECEIPT.md (item 8 of openid/authzen#795).

Usage (from the root of this repository):

    python3 -I mapping/map_registers.py            # write scenarios/receipt/*.scn
    python3 -I mapping/map_registers.py --check    # compare with the committed .scn files

A register is a JSON object with exactly the keys name, description,
complete_within (30 or null) and entries; an entry has exactly the keys at,
kind (reservation, receipt, recovery or confirmation), effect and attempt,
and outcome for a receipt or a recovery receipt only.

One scenario is written for every attempt X reserved in a register and every
snapshot pk (the first k entries of the register) from its reservation on: if
the reservation of X is entry i of `entries`, counted from zero, then
k = i+1, ..., n. The scenario is named <register>__<X>__p<k> and holds the
entries i to k-1 of the register, each at its own time: entry i is the
activation, a receipt or recovery receipt for X (the same attempt and the same
effect) is the action register_receipt with its outcome as the data
receipt_outcome, and every other entry is a tick.

The expected reports (.expected, .exitcode) are written by hand, not by this
script.

Exit codes: 0 done (with --check: the committed scenarios are the generated
ones), 1 a difference with --check, 2 a register that is not of the expected
form.
"""
import argparse
import difflib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Relative to the root of grammar/, which resolves (spec "...") of a scenario.
DEADLINE_SPEC = "../specs/receipt_deadline.triel"
NO_DEADLINE_SPEC = "../specs/receipt_no_deadline.triel"

REGISTER_KEYS = {"name", "description", "complete_within", "entries"}
ENTRY_KEYS = {"at", "kind", "effect", "attempt"}
KINDS_WITH_OUTCOME = {"receipt", "recovery"}
KINDS = {"reservation", "confirmation"} | KINDS_WITH_OUTCOME

NAME_RE = re.compile(r"[a-z0-9][a-z0-9-]*")
AT_RE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", re.ASCII)
ID_RE = re.compile(r"[A-Z][A-Z0-9]*")
OUTCOME_RE = re.compile(r"[a-z]+")


class BadInput(Exception):
    """A register that is not of the form of README.md and MAPPING_RECEIPT.md."""


def _match(regex, value) -> bool:
    return isinstance(value, str) and regex.fullmatch(value) is not None


def _read(path: Path) -> dict:
    try:
        reg = json.loads(path.read_bytes().decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as e:
        raise BadInput(f"{path.name}: not JSON: {e}") from None
    if not isinstance(reg, dict):
        raise BadInput(f"{path.name}: not a JSON object")
    if set(reg) != REGISTER_KEYS:
        raise BadInput(f"{path.name}: the keys are {sorted(reg)}, not {sorted(REGISTER_KEYS)}")
    name = reg["name"]
    if not _match(NAME_RE, name):
        raise BadInput(f"{path.name}: name {name!r} is not of the form [a-z0-9][a-z0-9-]*")
    if name != path.stem:
        raise BadInput(f"{path.name}: name {name!r} is not the name of the file")
    cw = reg["complete_within"]
    if cw is not None and not (type(cw) is int and cw == 30):
        raise BadInput(f"{path.name}: complete_within is {cw!r}, not 30 or null")
    entries = reg["entries"]
    if not isinstance(entries, list):
        raise BadInput(f"{path.name}: entries is not a list")
    reserved = set()
    for j, e in enumerate(entries):
        where = f"{path.name}: entry {j}"
        if not isinstance(e, dict):
            raise BadInput(f"{where}: not a JSON object")
        kind = e.get("kind")
        if kind not in KINDS:
            raise BadInput(f"{where}: kind {kind!r} is not one of {sorted(KINDS)}")
        keys = ENTRY_KEYS | ({"outcome"} if kind in KINDS_WITH_OUTCOME else set())
        if set(e) != keys:
            raise BadInput(f"{where}: the keys are {sorted(e)}, not {sorted(keys)}")
        if not _match(AT_RE, e["at"]):
            raise BadInput(f"{where}: at {e['at']!r} is not of the form YYYY-MM-DDThh:mm:ssZ")
        for key in ("effect", "attempt"):
            if not _match(ID_RE, e[key]):
                raise BadInput(f"{where}: {key} {e[key]!r} is not of the form [A-Z][A-Z0-9]*")
        if "outcome" in e and not _match(OUTCOME_RE, e["outcome"]):
            raise BadInput(f"{where}: outcome {e['outcome']!r} is not of the form [a-z]+")
        if kind == "reservation":
            if e["attempt"] in reserved:
                raise BadInput(f"{where}: attempt {e['attempt']} is reserved twice")
            reserved.add(e["attempt"])
    return reg


def _describe(e: dict) -> str:
    words = [e["kind"], e["effect"], e["attempt"]]
    if "outcome" in e:
        words.append(e["outcome"])
    return " ".join(words)


def _scenario(reg: dict, i: int, k: int) -> tuple:
    entries = reg["entries"]
    res = entries[i]
    attempt, effect = res["attempt"], res["effect"]
    name = f"{reg['name']}__{attempt}__p{k}"
    spec = DEADLINE_SPEC if reg["complete_within"] is not None else NO_DEADLINE_SPEC
    lines = [
        "; Generated by mapping/map_registers.py; do not edit (MAPPING_RECEIPT.md).",
        f"; Register registers/{reg['name']}.json, attempt {attempt} of effect {effect},",
        f"; snapshot p{k}: the first {k} entries of the register; the trace holds",
        f"; entries {i + 1} to {k}, from the reservation of {attempt} on.",
        f"(scenario {name}",
        f'  (spec "{spec}")',
    ]
    for j in range(i, k):
        e = entries[j]
        if j == i:
            event, data = "(activate)", "(data)"
        elif (e["kind"] in KINDS_WITH_OUTCOME
              and e["attempt"] == attempt and e["effect"] == effect):
            event = "(act pep register_receipt must)"
            data = f'(data (receipt_outcome (str "{e["outcome"]}")))'
        else:
            event, data = "(tick)", "(data)"
        lines.append(f"  ; entry {j - i}: register entry {j + 1}, {_describe(e)}")
        lines.append(f'  (entry "{e["at"]}" {event}')
        lines.append(f"    {data})")
    lines[-1] += ")"
    return f"{name}.scn", "\n".join(lines) + "\n"


def generate(registers: Path) -> dict:
    """{file name of a .scn: its text} for every *.json register of the folder."""
    regs = [_read(p) for p in sorted(Path(registers).glob("*.json"))]
    out = {}
    for reg in regs:
        n = len(reg["entries"])
        for i, e in enumerate(reg["entries"]):
            if e["kind"] != "reservation":
                continue
            for k in range(i + 1, n + 1):
                fname, text = _scenario(reg, i, k)
                out[fname] = text
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="compare with the committed scenarios")
    args = ap.parse_args(argv)
    registers = ROOT / "registers"
    target = ROOT / "scenarios" / "receipt"
    try:
        out = generate(registers)
    except BadInput as e:
        print(f"map_registers: {e}", file=sys.stderr)
        return 2
    if args.check:
        on_disk = {p.name for p in target.glob("*.scn")}
        status = 0
        for fname in sorted(on_disk | set(out)):
            if fname not in out:
                print(f"map_registers: {fname}: committed, not generated")
            elif fname not in on_disk:
                print(f"map_registers: {fname}: generated, not committed")
            have = (target / fname).read_bytes() if fname in on_disk else b""
            want = out.get(fname, "").encode("utf-8")
            if fname in out and fname in on_disk and have != want:
                print(f"map_registers: {fname}: differs")
            if have != want or fname not in out or fname not in on_disk:
                status = 1
                sys.stdout.writelines(difflib.unified_diff(
                    have.decode("utf-8", "replace").splitlines(True), want.decode("utf-8").splitlines(True),
                    f"committed/{fname}", f"generated/{fname}"))
        print(f"map_registers: {len(out)} scenarios"
              + (", committed scenarios match" if status == 0 else ", DIFFERENCES above"))
        return status
    target.mkdir(parents=True, exist_ok=True)
    for fname, text in sorted(out.items()):
        (target / fname).write_bytes(text.encode("utf-8"))
    print(f"map_registers: wrote {len(out)} scenarios to scenarios/receipt/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
