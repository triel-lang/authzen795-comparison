"""
Tests of mapping/map_registers.py, on small registers written by each test to
a temporary folder (not on registers/). They use only generate() and BadInput.
A scenario is read as an S-expression, so its comments and its layout do not
matter; what is checked is the name of the scenario, the specification, and
the entries: their times, events, data and order.

    python3 -I -m unittest discover -s mapping -p 'test_map_registers.py' -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from map_registers import BadInput, generate  # noqa: E402

DEADLINE = "../specs/receipt_deadline.triel"
NO_DEADLINE = "../specs/receipt_no_deadline.triel"

ACTIVATE = ("activate",)
TICK = ("tick",)
ACT = ("act", "pep", "register_receipt", "must")
NO_DATA = ()


def T(s):
    return f"2026-11-26T00:00:{s:02d}Z"


def res(s, effect, attempt):
    return {"at": T(s), "kind": "reservation", "effect": effect, "attempt": attempt}


def rcp(s, effect, attempt, outcome, kind="receipt"):
    return {"at": T(s), "kind": kind, "effect": effect, "attempt": attempt, "outcome": outcome}


def conf(s, effect, attempt):
    return {"at": T(s), "kind": "confirmation", "effect": effect, "attempt": attempt}


def register(name, entries, complete_within=30):
    return {"name": name, "description": "A register for a test.",
            "complete_within": complete_within, "entries": entries}


def outcome(value):
    return (("receipt_outcome", ("str", value)),)


class Str(str):
    """A string literal of a scenario, kept apart from a bare word."""


def parse(text):
    """The S-expression of a scenario: lists as tuples, literals as Str."""
    tokens, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c == ";":
            while i < n and text[i] != "\n":
                i += 1
        elif c in "()":
            tokens.append(c)
            i += 1
        elif c.isspace():
            i += 1
        elif c == '"':
            j = i + 1
            buf = []
            while j < n and text[j] != '"':
                if text[j] == "\\" and j + 1 < n:
                    j += 1
                buf.append(text[j])
                j += 1
            if j >= n:
                raise ValueError("unterminated string")
            tokens.append(Str("".join(buf)))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '();"':
                j += 1
            tokens.append(text[i:j])
            i = j
    pos = 0

    def read():
        nonlocal pos
        if pos >= len(tokens):
            raise ValueError("unexpected end")
        t = tokens[pos]
        pos += 1
        if t == "(" and not isinstance(t, Str):
            items = []
            while True:
                if pos >= len(tokens):
                    raise ValueError("unclosed list")
                if tokens[pos] == ")" and not isinstance(tokens[pos], Str):
                    pos += 1
                    return tuple(items)
                items.append(read())
        if t == ")" and not isinstance(t, Str):
            raise ValueError("unexpected )")
        return t

    tree = read()
    if pos != len(tokens):
        raise ValueError("text after the scenario")
    return tree


def plain(x):
    """A parsed form with every literal as ("str", value) only inside data."""
    if isinstance(x, tuple):
        return tuple(plain(y) for y in x)
    return str(x)


class Base(unittest.TestCase):

    def generate(self, *regs, files=None):
        """generate() on a folder with the given registers; any error is a failure."""
        with tempfile.TemporaryDirectory() as d:
            for reg in regs:
                (Path(d) / f"{reg['name']}.json").write_text(json.dumps(reg), encoding="utf-8")
            for fname, text in (files or {}).items():
                (Path(d) / fname).write_text(text, encoding="utf-8")
            try:
                out = generate(Path(d))
            except Exception as e:  # noqa: BLE001
                self.fail(f"generate() raised {type(e).__name__}: {e}")
        if not isinstance(out, dict):
            self.fail(f"generate() returned {type(out).__name__}, not dict")
        return out

    def assertBad(self, *regs, files=None):
        with tempfile.TemporaryDirectory() as d:
            for reg in regs:
                fname = reg.pop("_file", None) or f"{reg['name']}.json"
                (Path(d) / fname).write_text(json.dumps(reg), encoding="utf-8")
            for fname, text in (files or {}).items():
                (Path(d) / fname).write_text(text, encoding="utf-8")
            try:
                generate(Path(d))
            except BadInput:
                return
            except Exception as e:  # noqa: BLE001
                self.fail(f"generate() raised {type(e).__name__}, not BadInput: {e}")
            self.fail("generate() accepted the register; BadInput expected")

    def scenario(self, out, name):
        """(scenario name, spec, [(at, event, data), ...]) of <name>.scn."""
        fname = f"{name}.scn"
        self.assertIn(fname, out, f"no scenario {fname}; generated: {sorted(out)}")
        try:
            tree = parse(out[fname])
        except ValueError as e:
            self.fail(f"{fname} is not an S-expression: {e}")
        self.assertIsInstance(tree, tuple, fname)
        self.assertGreaterEqual(len(tree), 3, fname)
        self.assertEqual(tree[0], "scenario", fname)
        spec = tree[2]
        self.assertIsInstance(spec, tuple, fname)
        self.assertEqual(len(spec), 2, fname)
        self.assertEqual(spec[0], "spec", fname)
        self.assertIsInstance(spec[1], Str, fname)
        entries = []
        for e in tree[3:]:
            self.assertIsInstance(e, tuple, f"{fname}: {e!r}")
            self.assertEqual(len(e), 4, f"{fname}: {e!r}")
            self.assertEqual(e[0], "entry", f"{fname}: {e!r}")
            self.assertIsInstance(e[1], Str, f"{fname}: {e!r}")
            self.assertIsInstance(e[2], tuple, f"{fname}: {e!r}")
            self.assertIsInstance(e[3], tuple, f"{fname}: {e!r}")
            self.assertGreaterEqual(len(e[3]), 1, f"{fname}: {e!r}")
            self.assertEqual(e[3][0], "data", f"{fname}: {e!r}")
            entries.append((str(e[1]), plain(e[2]), self.data(fname, e[3][1:])))
        return plain(tree[1]), str(spec[1]), entries

    def data(self, fname, items):
        out = []
        for item in items:
            self.assertIsInstance(item, tuple, f"{fname}: data {item!r}")
            self.assertEqual(len(item), 2, f"{fname}: data {item!r}")
            value = item[1]
            self.assertIsInstance(value, tuple, f"{fname}: data {item!r}")
            self.assertEqual(len(value), 2, f"{fname}: data {item!r}")
            self.assertIsInstance(value[1], Str, f"{fname}: data {item!r}")
            out.append((str(item[0]), (str(value[0]), str(value[1]))))
        return tuple(out)

    def entries(self, out, name):
        return self.scenario(out, name)[2]


EXAMPLE = register("example", [res(0, "E1", "A1"), res(7, "E2", "B1"), rcp(12, "E1", "A1", "failure")])


class Snapshots(Base):
    """Which scenarios are written: one per reserved attempt and snapshot."""

    def test_example_files(self):
        out = self.generate(EXAMPLE)
        self.assertEqual(set(out), {"example__A1__p1.scn", "example__A1__p2.scn", "example__A1__p3.scn",
                                    "example__B1__p2.scn", "example__B1__p3.scn"})

    def test_example_a1_p3(self):
        out = self.generate(EXAMPLE)
        self.assertEqual(self.scenario(out, "example__A1__p3"), ("example__A1__p3", DEADLINE, [
            (T(0), ACTIVATE, NO_DATA),
            (T(7), TICK, NO_DATA),
            (T(12), ACT, outcome("failure")),
        ]))

    def test_example_every_snapshot(self):
        out = self.generate(EXAMPLE)
        self.assertEqual(self.entries(out, "example__A1__p1"), [(T(0), ACTIVATE, NO_DATA)])
        self.assertEqual(self.entries(out, "example__A1__p2"), [(T(0), ACTIVATE, NO_DATA), (T(7), TICK, NO_DATA)])
        self.assertEqual(self.entries(out, "example__B1__p2"), [(T(7), ACTIVATE, NO_DATA)])
        self.assertEqual(self.entries(out, "example__B1__p3"), [(T(7), ACTIVATE, NO_DATA), (T(12), TICK, NO_DATA)])

    def test_snapshot_where_the_reservation_is_last(self):
        reg = register("late", [res(0, "E1", "A1"), res(3, "E2", "B1"), res(4, "E3", "C1"), conf(9, "E1", "A1")])
        out = self.generate(reg)
        self.assertEqual(set(out), {"late__A1__p1.scn", "late__A1__p2.scn", "late__A1__p3.scn", "late__A1__p4.scn",
                                    "late__B1__p2.scn", "late__B1__p3.scn", "late__B1__p4.scn",
                                    "late__C1__p3.scn", "late__C1__p4.scn"})
        self.assertEqual(self.entries(out, "late__C1__p3"), [(T(4), ACTIVATE, NO_DATA)])
        self.assertEqual(self.entries(out, "late__C1__p4"), [(T(4), ACTIVATE, NO_DATA), (T(9), TICK, NO_DATA)])
        self.assertEqual(self.entries(out, "late__B1__p3"), [(T(3), ACTIVATE, NO_DATA), (T(4), TICK, NO_DATA)])

    def test_no_reservation_no_scenario(self):
        reg = register("none", [rcp(1, "E1", "A1", "success"), conf(2, "E1", "A1")])
        self.assertEqual(self.generate(reg), {})

    def test_several_registers(self):
        out = self.generate(register("one", [res(0, "E1", "A1")]), register("two", [res(1, "E1", "A1")]))
        self.assertEqual(set(out), {"one__A1__p1.scn", "two__A1__p1.scn"})
        self.assertEqual(self.entries(out, "two__A1__p1"), [(T(1), ACTIVATE, NO_DATA)])

    def test_name_inside_the_file(self):
        out = self.generate(EXAMPLE)
        for fname in out:
            self.assertEqual(self.scenario(out, fname[:-len(".scn")])[0], fname[:-len(".scn")])


class Events(Base):
    """Which entry is the activation, an action or a tick, at which time, with which data."""

    def test_receipt_of_another_attempt_of_the_same_effect_is_a_tick(self):
        reg = register("other", [res(0, "E1", "A1"), res(5, "E1", "A2"), rcp(8, "E1", "A2", "success")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "other__A1__p3"),
                         [(T(0), ACTIVATE, NO_DATA), (T(5), TICK, NO_DATA), (T(8), TICK, NO_DATA)])
        self.assertEqual(self.entries(out, "other__A2__p3"),
                         [(T(5), ACTIVATE, NO_DATA), (T(8), ACT, outcome("success"))])

    def test_receipt_of_the_attempt_with_another_effect_is_a_tick(self):
        reg = register("effect", [res(0, "E1", "A1"), rcp(6, "E2", "A1", "success")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "effect__A1__p2"), [(T(0), ACTIVATE, NO_DATA), (T(6), TICK, NO_DATA)])

    def test_recovery_receipt_is_an_action(self):
        reg = register("recovery", [res(0, "E1", "A1"), rcp(25, "E1", "A1", "unknown", kind="recovery")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "recovery__A1__p2"),
                         [(T(0), ACTIVATE, NO_DATA), (T(25), ACT, outcome("unknown"))])

    def test_confirmation_is_a_tick(self):
        reg = register("confirmed", [res(0, "E1", "A1"), conf(5, "E1", "A1")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "confirmed__A1__p2"), [(T(0), ACTIVATE, NO_DATA), (T(5), TICK, NO_DATA)])

    def test_entries_before_the_reservation_are_left_out(self):
        reg = register("before", [res(1, "E1", "A1"), rcp(2, "E1", "A1", "success"), res(3, "E2", "B1"),
                                  rcp(4, "E2", "B1", "failure")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "before__B1__p3"), [(T(3), ACTIVATE, NO_DATA)])
        self.assertEqual(self.entries(out, "before__B1__p4"),
                         [(T(3), ACTIVATE, NO_DATA), (T(4), ACT, outcome("failure"))])

    def test_outcome_is_the_data_of_the_action(self):
        reg = register("outcomes", [res(0, "E1", "A1"), rcp(3, "E1", "A1", "partial"),
                                    rcp(4, "E1", "A1", "success", kind="recovery")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "outcomes__A1__p3"), [
            (T(0), ACTIVATE, NO_DATA), (T(3), ACT, outcome("partial")), (T(4), ACT, outcome("success"))])

    def test_each_entry_at_its_own_time(self):
        reg = register("times", [conf(1, "E9", "Z9"), res(2, "E1", "A1"), res(13, "E2", "B1"), conf(24, "E2", "B1"),
                                 rcp(35, "E1", "A1", "failure"), rcp(46, "E3", "C1", "success")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "times__A1__p6"), [
            (T(2), ACTIVATE, NO_DATA), (T(13), TICK, NO_DATA), (T(24), TICK, NO_DATA),
            (T(35), ACT, outcome("failure")), (T(46), TICK, NO_DATA)])

    def test_times_that_decrease_are_kept(self):
        reg = register("decrease", [res(31, "E1", "A1"), res(5, "E2", "B1"), rcp(10, "E2", "B1", "success")])
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "decrease__A1__p3"),
                         [(T(31), ACTIVATE, NO_DATA), (T(5), TICK, NO_DATA), (T(10), TICK, NO_DATA)])
        self.assertEqual(self.entries(out, "decrease__B1__p3"),
                         [(T(5), ACTIVATE, NO_DATA), (T(10), ACT, outcome("success"))])

    def test_time_of_another_day(self):
        reg = register("day", [res(0, "E1", "A1")])
        reg["entries"].append({"at": "2027-01-02T03:04:05Z", "kind": "receipt", "effect": "E1", "attempt": "A1",
                               "outcome": "success"})
        out = self.generate(reg)
        self.assertEqual(self.entries(out, "day__A1__p2"),
                         [(T(0), ACTIVATE, NO_DATA), ("2027-01-02T03:04:05Z", ACT, outcome("success"))])


class Specifications(Base):
    """Which specification a scenario names."""

    def test_with_complete_within(self):
        out = self.generate(register("timed", [res(0, "E1", "A1"), res(1, "E2", "B1")]))
        for name in ("timed__A1__p1", "timed__A1__p2", "timed__B1__p2"):
            self.assertEqual(self.scenario(out, name)[1], DEADLINE, name)

    def test_without_complete_within(self):
        out = self.generate(register("untimed", [res(0, "E1", "A1"), res(1, "E2", "B1")], complete_within=None))
        for name in ("untimed__A1__p1", "untimed__A1__p2", "untimed__B1__p2"):
            self.assertEqual(self.scenario(out, name)[1], NO_DEADLINE, name)

    def test_both_in_one_folder(self):
        out = self.generate(register("timed", [res(0, "E1", "A1")]),
                            register("untimed", [res(0, "E1", "A1")], complete_within=None))
        self.assertEqual(self.scenario(out, "timed__A1__p1")[1], DEADLINE)
        self.assertEqual(self.scenario(out, "untimed__A1__p1")[1], NO_DEADLINE)


class BadRegisters(Base):
    """Every reason for BadInput, each in its own test."""

    def good(self, **change):
        reg = register("good", [res(0, "E1", "A1"), rcp(10, "E1", "A1", "success")])
        reg.update(change)
        return reg

    def test_good_register_is_accepted(self):
        self.assertEqual(len(self.generate(self.good())), 2)

    def test_complete_within_other_number(self):
        for value in (10, 31, 0, 60):
            with self.subTest(complete_within=value):
                self.assertBad(self.good(complete_within=value))

    def test_attempt_reserved_twice(self):
        self.assertBad(self.good(entries=[res(0, "E1", "A1"), res(5, "E1", "A1")]))

    def test_attempt_reserved_twice_for_two_effects(self):
        self.assertBad(self.good(entries=[res(0, "E1", "A1"), res(5, "E2", "A1")]))

    def test_name_not_the_file(self):
        reg = self.good(name="other")
        reg["_file"] = "good.json"
        self.assertBad(reg)

    def test_name_not_of_the_form(self):
        for name in ("Good", "good_register", "-good", "good.reg"):
            with self.subTest(name=name):
                self.assertBad(self.good(name=name))

    def test_unknown_kind(self):
        self.assertBad(self.good(entries=[res(0, "E1", "A1"), {"at": T(5), "kind": "handoff", "effect": "E1",
                                                                "attempt": "A1"}]))

    def test_at_not_of_the_form(self):
        for at in ("2026-11-26T00:00:10.5Z", "2026-11-26 00:00:10Z", "2026-11-26T00:00:10+00:00",
                   "2026-11-26T00:00Z", "2026-11-26T00:00:10z"):
            with self.subTest(at=at):
                bad = res(5, "E2", "B1")
                bad["at"] = at
                self.assertBad(self.good(entries=[res(0, "E1", "A1"), bad]))

    def test_effect_not_of_the_form(self):
        for effect in ("e1", "1E", "E-1", ""):
            with self.subTest(effect=effect):
                self.assertBad(self.good(entries=[res(0, "E1", "A1"), conf(5, effect, "A1")]))

    def test_attempt_not_of_the_form(self):
        for attempt in ("a1", "1A", "A_1", ""):
            with self.subTest(attempt=attempt):
                self.assertBad(self.good(entries=[res(0, "E1", attempt)]))

    def test_outcome_not_of_the_form(self):
        for value in ("Success", "network-error", "ok1", ""):
            with self.subTest(outcome=value):
                self.assertBad(self.good(entries=[res(0, "E1", "A1"), rcp(5, "E1", "A1", value)]))

    def test_extra_key_of_the_register(self):
        reg = self.good()
        reg["source"] = "test"
        self.assertBad(reg)

    def test_missing_key_of_the_register(self):
        reg = self.good()
        del reg["description"]
        self.assertBad(reg)

    def test_extra_key_of_an_entry(self):
        bad = rcp(5, "E1", "A1", "success")
        bad["hash"] = "abc"
        self.assertBad(self.good(entries=[res(0, "E1", "A1"), bad]))

    def test_outcome_of_a_reservation(self):
        bad = res(0, "E1", "A1")
        bad["outcome"] = "success"
        self.assertBad(self.good(entries=[bad]))

    def test_outcome_of_a_confirmation(self):
        bad = conf(5, "E1", "A1")
        bad["outcome"] = "failure"
        self.assertBad(self.good(entries=[res(0, "E1", "A1"), bad]))

    def test_receipt_without_outcome(self):
        bad = rcp(5, "E1", "A1", "success")
        del bad["outcome"]
        self.assertBad(self.good(entries=[res(0, "E1", "A1"), bad]))

    def test_file_not_json(self):
        self.assertBad(files={"broken.json": '{"name": "broken", '})

    def test_file_not_an_object(self):
        self.assertBad(files={"list.json": "[]"})

    def test_one_bad_register_among_good_ones(self):
        self.assertBad(self.good(), files={"broken.json": "not json"})


if __name__ == "__main__":
    unittest.main()
