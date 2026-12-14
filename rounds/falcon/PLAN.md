# Falcon-512 verification round: plan

Status: control recorded; baseline and cost breakdown in [README.md](README.md). Owner: TBD. Reviewer: TBD.

## Question

How much cheaper can compiler changes alone make Falcon-512 signature verification,
with the verifier source unchanged, and what does that do to its cost relative to ECDSA?
SHRiNCS validation fell from 3,125,359 to 1,494,011 steps (SHA-256) and from 462,057
to 376,841 (BLAKE2s) in [the pipeline round](../pipeline/README.md). This round asks
the same question for Falcon.

## Tracks

Two tracks share one harness and are scored separately. Neither may change the verifier.

| Track | Hash-to-point | OZ entries (L2 gas / steps, Scarb 2.18, not yet re-measured on our pin) |
| --- | --- | --- |
| `blake` | BLAKE2s XOF, non-standard | verify 12,809,640 / 104,854; hint-free verify 23,005,760 / 205,781 |
| `shake` | SHAKE-256, FIPS 206 draft | verify 50,163,668 / 312,892; hint-free verify 60,359,788 / 413,819 |
| control | ECDSA-STARK | verify 30,855 / 152 |

The BLAKE2s variant does not conform to FIPS 206 and needs cryptographic review before
any mainnet use. This round makes no claims about the security of either variant.

## Fixed workload

- Source: [OpenZeppelin/cairo-pq-verifiers](https://github.com/OpenZeppelin/cairo-pq-verifiers)
  at `bece5c07eeea5784e570c01108ec000d2d04ae40`: `crates/falcon_512/src` (verifier, hashing,
  packing, zq and fixtures), `crates/ntt/src` and `crates/ecdsa_stark/src`.
- Materialize these files from the pin by git object, as [signature.py](../flow/signature.py)
  does for Jezero, and record each file's digest. Any byte change to verifier source
  rejects the run.
- The harness only adds test entry points under this round. They call the verifier on
  the pinned fixtures; they do not reimplement or wrap it.
- Each track measures two entry points: the hinted verify (primary score) and the
  hint-free verify (secondary). Poseidon is out of scope.

## Correctness gate (before any score)

For each track and entry point, both arms must produce identical outcomes on:

1. the pinned valid fixture (accept);
2. one flipped bit in the signature, salt, message and public key (reject each);
3. an out-of-range coefficient, a wrong signature length and a hint inconsistent with s1
   on the hinted path (reject or the exact baseline panic);
4. a signature from the other track's hash (reject).

Any result or panic payload that differs from the baseline disqualifies the run. In the
pinned verifier every reject returns `false`, so each vector asserts its outcome and a
changed outcome fails the run. Rewrites
of Z_q arithmetic or the NTT need a Lean proof following [the proof round](../proof/README.md),
plus exact CASM template acceptance.

## Score and reporting

- Primary: cairo-test runner gas estimate for hinted verify, per track, ABBA,
  3% noise floor from `challenge.json`, with a repeat.
- Reported separately, never merged: steps, memory holes, range checks and other
  builtins, plus the Sierra and CASM sizes of the verifier.
- Headline: Falcon:ECDSA ratio in gas and in steps, per track, baseline and candidate.
- Guards: ECDSA verify must not regress. The existing SHRiNCS, corelib and
  application suites are re-run and every regression is listed.
- No tx/s, network fee or proving time claims come from these counters.

## Throughput (separate, after the round)

Falcon tx/s and ECDSA tx/s are measured end to end, not inferred from gas: the same
load against a Perseverance devnet with Falcon and with ECDSA accounts, on a named
configuration and build. Report it as a measurement of that configuration, not of mainnet.

## Build

Decisions: both tracks; the verifier is never edited; this round is internal to this
repository (no Yukon listing).

- Inputs, all materialized by digest, none edited: OZ `crates/falcon_512/src`,
  `crates/ntt/src`, `crates/bench_interface/src`, `crates/ecdsa_stark/src` at the pin, and
  the registry crate `corelib_imports` 0.1.3 (the version in the pinned `Scarb.lock`,
  checksum `sha256:1dbf8982484a6a085a143f2352dfbc716261c50c60551eb03bff5f0167260ad9`).
  The OZ `tests/` use `snforge_std` and are not used.
- `rounds/falcon/vectors.cairo`: the round's own `#[test]` entry points, for plain
  cairo-test. Per track and entry point: a paired `baseline_*` (builds inputs, no verify)
  and `verify_*`, plus the reject vectors above. Verification cost = verify minus baseline.
- `rounds/falcon/falcon.rs`: cairo-test driver linked against each arm, like
  [signature.rs](../flow/signature.rs), over a generated `cairo_project.toml`.
- `rounds/falcon/falcon.py`: materialize, run ABBA, review, write a receipt; `review.py`
  rechecks committed receipts. `tests/test_falcon.py` checks the review logic on its own.

## Steps and pull requests

1. Port check: the pinned sources must compile unmodified with the challenge's Cairo base.
   If they do not, stop; patching the verifier is not allowed.
2. PR 1, harness: this plan, `vectors.cairo`, driver, runner, review and unit tests.
   Judge and fixture changes only, no compiler change.
3. PR 2, control: same-build control receipts (base against base) for both tracks and
   ECDSA, the cost distribution (hash-to-point, unpacking, NTT, norm) and a README with
   the baseline numbers and Falcon:ECDSA ratios.
4. Then the round opens: one hypothesis per submission, per [CONTRIBUTING](../../CONTRIBUTING.md).
