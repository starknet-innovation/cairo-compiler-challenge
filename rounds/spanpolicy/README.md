# Opt-in for identity copy removal

The [copy optimization](../spancopy) deletes an input-dependent number
of metered iterations. Even when ownership is dead, a program inspecting
gas or running near exhaustion may observe a different result. Preserve
the previous sufficiently funded comparison. Gate both the rewrite and
its cost credit on an explicit compiler option, keeping all defaults
and bounded loop batching independent. Expect the default to match
the loop-divisor compiler and explicit selection to recover the
copy results on unmodified Falcon. Check both class pairs per profile,
full tests, negative cases and gas-sensitive behavior. No VM changes.

## Policy and evidence

[Compiler 475f8f709](policy.patch) follows 9660ffa9d. By default
`Optimizations` preserves the copy loop, independent of bounded loop
batching. Call `with_unmetered_identity_copy_elision(true)` only for
sufficiently funded programs whose semantics do not depend on exact gas.
Explicit false disables the rewrite and its specialization size credit.

Two [fixtures](fixtures/probe/lib.cairo) distinguish the behaviors.
Initial calibration with a 35,000 charge threshold and a 45,000 budget
failed to distinguish them. The unoptimized copy successfully completed
at 40,170 total estimated gas, compared with 12,180 after bypass.
The retained controls inspect the 20,000 charge threshold and exercise a
24,000 budget between those totals. Both assertions hold under the default.
The opt-in case observes less gas spent and succeeds where the default runs
out. These are intentional counterexamples to unconditional equivalence.

The [capture](capture.json) records the two outcomes, 44 cases per run,
two ABBA repetitions and SHA-256 digests of all eight compiled account
pairs. The default reproduces the [invariant-divisor](../falcon512/ntt)
classes and counters. Explicit enabling reproduces the [span](../spancopy)
classes and counters. See [the later merge](../pqmetered) for an additional
optimization preserving the position of individual withdrawals.
The [copy proof](../spancopy/Copy.lean) concerns values and ownership
under its stated assumptions. The policy change adds no new arithmetic
transformation. All 187 compiler and lowering tests passed with the Rust
format and Clippy checks.

Use the release setup of the [Falcon workload](../falcon512/README.md)
at 475f8f709, the unmodified project from workload.py and a fresh directory.

```sh
python3 -B build.py "$TREE" "$OUT"
python3 -B capture.py "$TREE" "$OUT" "$PROJECT" "$OUT/receipt.json"
```

Exact executable hashes can depend on local build paths. Compare the
class digests and VM observation records for the policy distinction.
