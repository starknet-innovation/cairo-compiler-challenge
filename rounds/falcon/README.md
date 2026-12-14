# Falcon-512 verification: control and baseline

Same-build control before any candidate. Plan and rules: [PLAN.md](PLAN.md).

## Question

How much cheaper can compiler changes alone make Falcon-512 signature verification,
with the verifier source unchanged, and what does that do to its cost relative to ECDSA?

## Tracks

| Track | Hash-to-point | Primary entry | Secondary entry |
| --- | --- | --- | --- |
| `blake` | BLAKE2s XOF, non-standard | `Falcon512Verifier` (hint) | `Falcon512DirectVerifier` |
| `shake` | SHAKE-256, FIPS 206 draft | `Falcon512ShakeVerifier` (hint) | `Falcon512ShakeDirectVerifier` |
| control | ECDSA-STARK | `EcdsaStarkVerifier` | |

Tracks are scored separately. Poseidon is out of scope.

## Fixed inputs and pins

- Compiler: challenge base `5972a12ede7ef3e197da187f10c5ff20ca47278b` on both arms,
  driver [falcon.rs](falcon.rs) linked by `rounds/flow/link.py`, driver SHA-256
  `ce155f11…e2fb`.
- Verifier: OpenZeppelin/cairo-pq-verifiers `bece5c07eeea5784e570c01108ec000d2d04ae40`,
  `crates/{falcon_512,ntt,bench_interface,ecdsa_stark}/src` materialized by git object,
  plus registry `corelib_imports` 0.1.3 (`sha256:1dbf8982…0ad9`). 22 files, map digest
  `24ad4833…ba77`. Any byte change rejects the receipt.
- Fixtures: the pinned `fixtures::blake` and `fixtures::shake` keypairs and signatures.
  ECDSA vector: corelib `test_ecdsa` (`core/src/test/ec_test.cairo`).
- Harness: [vectors.cairo](vectors.cairo), 82 `#[test]` entries, 85,069 Sierra
  statements for the whole test program.
- Host: Apple M5, 10 logical cores, macOS 27.2.1, Rust 1.97.1, Python 3.14.7, one
  Rayon thread.

## Correctness gate

44 `reject_*` vectors assert `verify == false` on both arms: one flipped bit in s1, salt,
message hash, public key and mul_hint; a non-canonical s1 slot; an oversized salt;
short and long signatures; a short public key; and the other track's signature. Two
ECDSA rejects cover a wrong r and a flipped message bit. Every pinned reject returns
`false`; none panics. A candidate passes only if every vector passes on both arms and
the test set is identical.

## Scoring

- Primary, per track: cairo-test runner gas estimate of the hint verify,
  `verify_<entry>` minus `baseline_<entry>`. ABBA, repeated, 3% noise floor from
  [challenge.json](../../challenge.json).
- Secondary, per track: the direct (hint-free) verify.
- Reported separately, never merged: steps, memory holes, range checks and other
  builtins.
- Guard: ECDSA verify must not regress on any counter. `review.py` rejects the receipt
  otherwise.

## Control

[control-one.json](control-one.json) and [control-two.json](control-two.json): base
against base, two independent ABBA runs. Both report 0 changed of 82 tests, and every
counter is bit-identical within and across runs.

## Baseline

Verification cost (verify minus baseline) at the pin.

| Entry | Gas | Steps | Holes | Range checks | Bitwise | EC op |
|---|---:|---:|---:|---:|---:|---:|
| `blake_hint` | 12,808,540 | 104,843 | 8,643 | 18,601 | 0 | 0 |
| `blake_direct` | 22,983,810 | 205,572 | 6,168 | 25,265 | 0 | 0 |
| `shake_hint` | 50,162,668 | 312,881 | 9,489 | 65,952 | 21,816 | 0 |
| `shake_direct` | 60,337,938 | 413,610 | 7,014 | 72,616 | 21,816 | 0 |
| `ecdsa` | 31,475 | 187 | 0 | 6 | 0 | 3 |

OZ reports 12,809,640 gas / 104,854 steps for BLAKE2s hint verify under Scarb 2.18; the
Falcon entries agree within 0.01%. The ECDSA vector costs 31,475 / 187 here against
OZ's 30,855 / 152, from a different vector and harness.

## Cost breakdown

Stage pairs `<track>_stage_<name>` call into the verifier crates on the valid fixture.

- Unpack: the verifier itself, made to return `false` at the salt check that follows
  unpacking (oversized salt). Length checks, two or three canonical unpacks and the
  salt bound.
- Hash-to-point: `hash_to_point_512` or `hash_to_point_shake_512`, as the verifiers call
  them.
- NTT: `ntt_falcon512_fast_u16_unchecked` on s1. The count is identical on both tracks'
  data and, in a preliminary run, on mul_hint; the hint core runs it twice.
- INTT: `intt` with `config()` on the unreduced products, as the direct core calls it.
- Hint check and norm, products and norm: full verify minus the stages above.

| `blake_hint` stage | Gas | Share | Steps | Share |
|---|---:|---:|---:|---:|
| Unpack, 3 polynomials | 1,914,370 | 14.9% | 15,857 | 15.1% |
| Hash-to-point, BLAKE2s | 2,691,150 | 21.0% | 23,018 | 22.0% |
| Forward NTT ×2 | 4,274,820 | 33.4% | 31,278 | 29.8% |
| Hint check and norm | 3,928,200 | 30.7% | 34,690 | 33.1% |

| `shake_hint` stage | Gas | Share | Steps | Share |
|---|---:|---:|---:|---:|
| Unpack, 3 polynomials | 1,914,220 | 3.8% | 15,857 | 5.1% |
| Hash-to-point, SHAKE-256 | 40,063,338 | 79.9% | 231,223 | 73.9% |
| Forward NTT ×2 | 4,274,820 | 8.5% | 31,278 | 10.0% |
| Hint check and norm | 3,910,290 | 7.8% | 34,523 | 11.0% |

| `blake_direct` stage | Gas | Share | Steps | Share |
|---|---:|---:|---:|---:|
| Unpack, 2 polynomials | 1,276,320 | 5.6% | 10,569 | 5.1% |
| Hash-to-point, BLAKE2s | 2,691,150 | 11.7% | 23,018 | 11.2% |
| Forward NTT | 2,137,410 | 9.3% | 15,639 | 7.6% |
| INTT | 13,891,110 | 60.4% | 129,650 | 63.1% |
| Products and norm | 2,987,820 | 13.0% | 26,696 | 13.0% |

| `shake_direct` stage | Gas | Share | Steps | Share |
|---|---:|---:|---:|---:|
| Unpack, 2 polynomials | 1,276,070 | 2.1% | 10,568 | 2.6% |
| Hash-to-point, SHAKE-256 | 40,063,338 | 66.4% | 231,223 | 55.9% |
| Forward NTT | 2,137,410 | 3.5% | 15,639 | 3.8% |
| INTT | 13,891,110 | 23.0% | 129,650 | 31.3% |
| Products and norm | 2,970,010 | 4.9% | 26,530 | 6.4% |

The last row absorbs the residual. Independent check: the verifiers call crate-private
`u16` cores, so the harness measures the public felt wrappers `verify_512_with_hint` and
`verify_512_direct` instead. Unpack + hash + public core exceeds the full verify by
29,381 steps / 3,261,860 gas / 4,620 range checks on `blake_hint` and 19,620 /
2,178,170 / 3,083 on `blake_direct` (SHAKE within 9 steps). That is 3:2, the number of
512-coefficient felt-to-u16 conversions each wrapper adds, consistent with about 9,800
steps, 1.09M gas and 1,540 range checks per conversion. The conversion is inferred from
the ratio, not measured on its own.

## Falcon:ECDSA

| Track | Entry | Gas ratio | Steps ratio |
|---|---|---:|---:|
| `blake` | hint (primary) | 407 | 561 |
| `blake` | direct | 730 | 1,099 |
| `shake` | hint (primary) | 1,594 | 1,673 |
| `shake` | direct | 1,917 | 2,212 |

## Reproduction

From the challenge root, with `workspace/base` at the challenge pin and OZ cloned at
`../cairo-pq-verifiers`:

```
python3 rounds/flow/link.py workspace/base workspace/base-falcon ../falcon/falcon.rs
python3 rounds/falcon/falcon.py OUT.json --baseline base --candidate base --corelib corelib_imports-0.1.3.tar.zst
python3 rounds/falcon/review.py
python3 -m unittest discover -s tests
```

Without `--corelib` the tarball is fetched from scarbs.xyz and checked by SHA-256.

## Limitations

- Gas is the cairo-test runner's estimate, not a network fee. No proving time.
- No tx/s. Throughput is a later end-to-end devnet measurement (see PLAN.md).
- The BLAKE2s variant does not conform to FIPS 206 and needs cryptographic review before
  any use. No security claim is made for either variant.
- The ECDSA control is corelib's test vector, not an account signature.
- Stage costs come from separate tests, so cross-stage inlining in the full verify is
  not attributed. The unpack stage includes the salt bound check; the hash stage repeats
  it.
- Sierra statements cover the whole test program; the verifier's own Sierra and CASM
  sizes are not split out.
