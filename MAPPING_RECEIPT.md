# Mapping of the registers of item 8 to TRIEL scenarios

This file records every decision by which `mapping/map_registers.py` turns the registers of [`registers/`](registers/) into scenarios of `specs/receipt_deadline.triel` and `specs/receipt_no_deadline.triel`, and why. It was committed, with the registers, the scenarios and the expected reports, before the evaluator was first run on them (README.md, "Items 8 and 9").

The registers were written for this repository. They are not VATE vectors, and the VATE vectors have no register with a moving clock. Item 8 of the Failure semantics of openid/authzen#795, as read on 2026-11-26, is quoted in README.md with item 9; item 1 is quoted there in the section "Item 6, as read", and the lines of item 3 on which a decision rests are quoted in that decision.

One `complete_within` for a whole register is a simplification of these vectors: item 8 counts the deadline of each attempt from its own reservation entry, and nothing in items 1, 3, 8 and 9 makes the value the same for all attempts of a register. Every register here has `complete_within` 30 for all its attempts, or none for all.

## Inputs

- A register is one JSON file `registers/<name>.json` with exactly the keys `name` (the name of the file without `.json`), `description`, `complete_within` (30 or `null`) and `entries`.
- `entries` is the register in the order of registration. An entry has exactly the keys `at` (the registration time, `YYYY-MM-DDThh:mm:ssZ`), `kind` (`reservation`, `receipt`, `recovery` or `confirmation`), `effect` and `attempt` (the logical-effect identifier and the attempt), and `outcome` for a `receipt` or a `recovery` (a recovery receipt) only.
- The script checks this form and stops with exit code 2 on anything else. It does not check that an `outcome` is one of item 1: that is the invariant `outcome_of_item_1` of the specifications (decision 5).
- `description` is for the reader; the script does not read it.

## Shape of a scenario

- One scenario is written for every attempt X reserved in a register and every snapshot `pk` from its reservation on (decision 7). It is named `<register>__<X>__p<k>`.
- The specification is `(spec "../specs/receipt_deadline.triel")` when `complete_within` is 30 and `(spec "../specs/receipt_no_deadline.triel")` when it is `null`, named from the root of grammar, as in `MAPPING.md`.
- Entry 0, the activation, is the reservation of X. Every later entry of the snapshot follows, in the order of the register, at its own time `at`: a receipt or a recovery receipt for X is `(act pep register_receipt must)` with the data `receipt_outcome`, and every other entry is `(tick)` with no data.
- No time is invented and none is rounded: the time of an entry is its `at`. The evaluator reads times to the second.

## Decision 1: one instance is one attempt

One instance of the specification is one attempt. Its activation is the reservation entry of that attempt, and the deadline of the term `pep MUST register_receipt WITHIN 30 SECONDS` is counted from the time of the activation, which is the registration time of the reservation. This is the deadline of item 8 with `complete_within` = 30. The obligation of item 8 is stated per attempt, so the instance is too.

> the status of the obligation for an attempt from the register

> The deadline is the registration time of the reservation entry plus `complete_within` seconds

## Decision 2: a receipt for the attempt is the action; every other entry is a tick

A receipt or a recovery receipt for the attempt of the instance is the action `register_receipt` of `pep`. Every other entry of the register is a tick at its own time. A tick is how the trace shows that time has passed. Item 8 counts any entry after the deadline, for any effect or attempt, so every entry of the register, whatever it is about, is in the trace of every attempt reserved before it. The verdict of an obligation with a deadline is BREACHED only when the trace has an entry later than the deadline; the tick gives it that entry.

> registered after the deadline and no such receipt

> the register holds any entry, for any effect or attempt, registered after the deadline

## Decision 3: "a receipt for that attempt" is a receipt of the same attempt of the same effect

A receipt counts for the attempt of the instance only when it names the same attempt and the same effect. A receipt of another attempt of the same effect is a tick; so is a receipt that names the attempt with another effect. An attempt is reserved once in a register, and the script refuses a register that reserves the same attempt twice: otherwise it would not be clear which reservation the deadline starts from.

> if a receipt for that attempt is registered no later than the deadline

## Decision 4: a recovery receipt is a receipt for the attempt it resolves

A recovery receipt references the attempt it resolves (item 3), so it is a receipt for that attempt and fulfils the obligation when it is registered no later than the deadline (register `recovery-in-time`). This is our choice. Item 8 says "a receipt", and item 3 calls the later evidence "a new receipt", which supports it; but item 8 does not name the recovery receipt. Question 2 to the author (README.md, "Items 8 and 9").

> It references the original decision, the logical-effect identifier and the attempt it resolves

> Later evidence that establishes the result is registered as a new receipt

## Decision 5: the outcome is data, not part of the action

The `outcome` of a receipt is the data of the action, the factor `receipt_outcome`; it is not part of the action. The verdict of the obligation reads only the times and the events of the trace, so the status does not depend on the outcome. The invariant `outcome_of_item_1` marks a value that is not one of item 1: it is F at a receipt with such a value, and U otherwise.

For `unknown` the text gives the answer: a receipt with `unknown` registered in time fulfils the obligation (register `unknown-in-time`). For a value that is not one of item 1, such as `partial` (register `outcome-outside-item-1`), the text gives no answer. We read it the same way: the obligation is fulfilled, and the invariant reports the value. Question 3 to the author.

> This status is separate from the receipt's `outcome`

> a receipt with `unknown` registered in time fulfils the obligation

> `outcome` is one of `success`, `failure` or `unknown`

## Decision 6: entries before the reservation are not in the trace

The trace of an attempt starts at its reservation. An entry registered before it says nothing about the obligation of the attempt: the deadline is counted from the reservation, and an entry before it cannot be after the deadline.

> The deadline is the registration time of the reservation entry plus `complete_within` seconds

## Decision 7: a snapshot is the first k entries of the register

The snapshot `pk` is the register as it stands after its first k entries. One scenario is written for every attempt and every snapshot from its reservation on, from the snapshot whose last entry is the reservation to the whole register. A verifier reads the register at some state; the series of snapshots lets `compare/finality.py` check that a decided status stays the same at every later state (item 9, applied to the status of item 8).

> whatever is decided for an attempt at one snapshot, and a completed effect, is the same at every later snapshot

> read with every entry up to one registered after the deadline

## Decision 8: times that decrease

When the time of an entry in the trace of an attempt, from its reservation on, is lower than the time of the entry before it, the evaluator rejects the trace: there is no verdict for that snapshot (register `times-decrease`). Item 8 gives a verdict only for a register whose times do not decrease, so the mapping gives no verdict there, as item 8 gives none.

A decrease before the reservation of an attempt is not in its trace (decision 6), so the attempt gets a status although the register is not one for which item 8 gives a verdict (register `decrease-before-reservation`, attempt B1). This is a limit of the mapping: the script does not check the order of the times of a whole register. It is kept, not hidden: the README gives the status of B1 and says that item 8 gives no verdict for such a register.

> The verdict holds for a register whose registration times do not decrease

## Decision 9: a confirmation of non-execution is a tick

Item 8 does not name an authoritative confirmation that the attempt did not execute. It is an entry of the register, so it is a tick (decision 2). An attempt confirmed as not executed, with no receipt, is breached once the register holds an entry after its deadline (register `two-attempts`, attempt A1). This is our choice. Item 8 also says that a breach comes after the operation has run, which points to another reading: that an attempt confirmed as not executed has no obligation left to breach. Question 1 to the author.

> A breach comes after the operation has run, so it cannot turn the decision into a DENY

> or authoritative confirmation that the attempt did not execute

## Decision 10: without `complete_within`, an obligation without a deadline

A register without `complete_within` is mapped to `specs/receipt_no_deadline.triel`, whose term `pep MUST register_receipt` has no deadline. In TRIEL an obligation without a deadline is never breached: it is pending until the action, then fulfilled. This is our rendering of the last sentence of item 8 (register `no-deadline`); item 8 names no status for such a register, and "pending" is the status of the TRIEL obligation, not a status that item 8 gives.

> Without `complete_within`, a missing receipt is never evidence of non-compliance
