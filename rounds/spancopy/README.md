# Non-escaping span copies

## Plan before measurement

Start from the invariant-divisor compiler b9d3ecdc0. On the direct
Falcon-512 tests the initial copy into an owned array takes 7,694 steps.
The two temporary half-block drains account for a further 20,208. Try
removing the initial copy when its array is consumed only as an immutable
span, proving the loop returns exactly the same elements and respecting
the distinction between ownership and snapshots. Never fabricate a mutable
array from a snapshot. Preserve effects, branch behavior, panic paths,
buffer order and live borrows. Reject non-empty destinations, transforms,
extra outputs, dynamic side effects and ownership escape. Avoid source,
symbol and workload-specific matching. Require a Lean proof of the accepted
rule and independent negative controls before advocating adoption.

Replay unchanged full Falcon tests and account class exports against stock
5972a12ed with the sibling round's pins, host and counters. Isolate this
new delta against b9d3ecdc0. Reject compiler changes that violate ownership,
cause new failures or increase steps, gas, holes or checks. Preserve
unsuccessful trials separately. Scope excludes programs observing remaining
gas and underfunded executions. No change to the runner, verifier or OS.

## Compiler change and correctness boundary

[This patch](span-copy.patch) applies to `b9d3ecdc0` and produces the tree of
`a0e88d944`. The pass matches one exact generated loop using the compiler's
core operation identities, SSA input bindings, result selectors, recursive
edge and return. Starting with an empty array, every successful iteration
pops one snapshot, unboxes it, and appends precisely its value. The consumer
may observe the owned destination only through a single snapshot. The
original owner must then be dead. The pass inlines this small generated
consumer and substitutes a destructure of the source span for that
snapshot. Ownership is never manufactured from the immutable input.

[Copy.lean](Copy.lean) proves by induction that given sufficient successful
gas checks the loop returns the initial destination followed by the whole
source, with the cursor exhausted. Starting from an empty destination,
every continuation observing only the immutable element sequence therefore
receives identical values. An empty input still reaches the original
consumer, including a possible bounds panic. The proof assumes ordinary
typed array and snapshot semantics and sufficient gas. It covers neither the
Rust shape recognizer and inliner nor observability of pointer identity,
remaining gas or underfunded runs. Rejections include a changed element,
a nonempty initial destination, an extra assertion and continued ownership.

The [first pilot](pilot-no-credit.log.gz) exposed a cost model failure.
Inlining charged a 105-word first consumer to its caller. The caller's
local estimate of 301 against 288 for the base exceeded the 80% limit.
The compiler declined the specialized variant and reintroduced the copy
and dynamic inverse divisions, raising the inverse to 128,148 steps and
the direct BLAKE2s test to 196,592. The final policy credits one moved
specialized generated consumer only when it has one use in the caller,
fits the existing small-inline limit and passes the same checks. This is
a local size heuristic. Other callers may still need the same consumer.
The final class sizes are checked independently. To reproduce the failed
policy with the same lowering, start from the candidate and restore only
`crates/cairo-lang-lowering/src/specialization.rs` from `b9d3ecdc0` in
a separate checkout. This leaves the credit helper unused.

## Results

Apple M4 Max, one Rayon thread, identical Cairo sources. Each entry below
compares upstream `5972a12ed` to the complete `a0e88d944` compiler. Gas
estimates include the runner harness. Account tests include deployment.

| Direct test | VM steps | Estimated gas | Range checks | Holes |
|---|---:|---:|---:|---:|
| SHAKE | 413,816 → 350,327 | 60,358,508 → 52,279,628 | 72,617 → 57,531 | 7,015 → 7,498 |
| BLAKE2s | 205,778 → 182,980 | 23,004,380 → 20,454,400 | 25,266 → 22,170 | 6,169 → 6,526 |
| SHAKE account | 420,267 → 356,631 | 63,618,768 → 55,525,218 | 73,149 → 58,063 | 7,182 → 7,668 |
| BLAKE2s account | 212,235 → 189,290 | 26,265,240 → 23,700,590 | 25,798 → 22,702 | 6,336 → 6,696 |

Relative to the preceding [modulus pass](../nttloops/README.md), the inverse
falls from 122,258 to 114,548 steps, including a 7,694-step copy and 16
net steps in surrounding control flow. Ten of 44 tests save 7,710 steps,
806,910 gas and 513 checks each. Holes do not change relative to that
compiler. All remaining tests including both hint variants are unchanged.
The 14,600-step forward transform brings both transforms to 129,148 steps,
36.86% of SHAKE direct and 70.58% of BLAKE2s direct.
The remaining two temporary half-block drains cost 9,840 and 10,368 steps.
They append into nonempty destinations and require a separate scheduling
proof. No savings from those drains are claimed. The user target of 3×
fewer steps on complete verification is unmet.

## Replay

The compiler passed Rust format checks, Clippy, all 43 compiler and 144
lowering tests. The [focused fixture](fixture/probe/lib.cairo) covers a
subspan, an empty read panic, a field wrap and an independently mutable copy.
The stored scope traces check that only the read-only case loses its loop.
The offline replay also compares all 5,120 VM division witnesses with the
prior round, checks the ten emitted arithmetic windows and reruns the
arithmetic and copy proofs with Lean 4.37.0.

From the challenge root, S is a clean built stock compiler, N the previous
modulus compiler and C the candidate. P and J are the Perseverance and
Jezero checkouts described in [the workload](../falcon512/README.md).
The capture uses the identical stock CLI SHA-256 digests as the previous
round. An earlier control was dropped when a concurrent unrelated build
replaced cairo-test. A detached stock checkout with the original binaries
was used for the complete control and both new ABBA runs.

```sh
python3 -B rounds/spancopy/replay.py
W=$(mktemp -d)
for compiler in "$N" "$C"; do
  "$compiler/target/release/cairo-test" --run-profiler scoped --print-resource-usage rounds/spancopy/fixture
done
cache=$(scarb cache path)
python3 -B rounds/falcon512/capture.py "$S" "$C" "$P" "$J" "$cache" "$W/bench"
python3 -B rounds/falcon512/differential.py "$P" "$J" "$cache" "$W/diff" "$S" "$C"
python3 -B rounds/falcon512/export.py "$W/bench" "$S" "$C" "$J" "$W/export"
python3 -B rounds/spancopy/replay.py "$C" "$W/bench/source/test"
python3 -B rounds/falcon512/bundle.py "$P" "$W/accounts.zip" "rounds/spancopy/measured=$W/export/classes"
```

The [measured classes](measured/classes.json) give both Sierra and compiled
class hashes. The [capture](measured/capture.json) references stock logs by
digest in the sibling Falcon round. The [differential
receipt](measured/differential.json) uses the independent signers and
coefficient oracles of that round. These results do not measure node
admission, microseconds or proving throughput.

Both direct classes shrink by 37 Sierra and 77 CASM words against
`b9d3ecdc0`. Both hint class pairs are byte-identical. The four variants
retain their ABIs and selectors. The two-compiler handoff archive produced
by the command above has SHA-256
`637dcf01866fbeda500c383560bad7dacdb405673aac1cbd491aecb6976075e7`.
