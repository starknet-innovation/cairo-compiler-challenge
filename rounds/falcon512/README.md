# Falcon-512 end-to-end verification

## Plan before measurement

Measure a complete direct Falcon verification with SHAKE-256 hash-to-point on
the OpenZeppelin source pinned by Perseverance at
`5343a76c2c725b664b13525823ddb5e19190141b`. Exercise canonical packed input
decoding, the 40-byte salt and 32-byte transaction digest, the full message
point, a forward NTT, pointwise products, the full inverse NTT, and the norm
test. Measure account validation including constructor and test setup as
a separate boundary. Compare to the optional hint mode, which checks the
product using two forward transforms, and to the distinct BLAKE2s profile.
Keep the no-hint SHAKE verifier as the primary acceptance target.

Compare the challenge stock compiler `5972a12ed` to `953a81ec1`, and then to
compiler-only changes. Preserve the same Cairo inputs, entrypoint selectors,
ABI, independent reference signatures and rejection behavior. Quantify VM steps,
estimated gas, holes, range checks and both class hashes, with repeated ABBA
execution counters. Attribute the inclusive NTT step share to establish
whether a threefold step reduction is possible from NTT specialization alone.
An isolated transform or single butterfly stage cannot stand in for a full
signature. No wall time, proving throughput or node admission is inferred.

The generated forward transform has no runtime stage loop and uses final
bounded divrem by 12289. The direct inverse uses the general loop engine.
This distinction could limit improvements from loop optimizations and affect
code size. Keep the unmodified implementation and preserve all regressions.

## Workload boundaries

[Perseverance's vendored OpenZeppelin verifier](https://github.com/starknet-innovation/perseverance/tree/5343a76c2c725b664b13525823ddb5e19190141b/tests/support/devnet-fixture/pq/cairo-pq-verifiers)
provides the Cairo source, account component, hash functions and two sampler
fixtures under its [MIT license](https://github.com/starknet-innovation/perseverance/blob/5343a76c2c725b664b13525823ddb5e19190141b/tests/support/devnet-fixture/pq/cairo-pq-verifiers/LICENSE).
The upstream reference is OpenZeppelin `bece5c07eeea5784e570c01108ec000d2d04ae40`.
[workload.py](workload.py) reads the exact Git objects, checks that
`vectors/falcon/shake.cairo` from Jezero `43eb5c4cd` matches byte for byte and
uses the locked Scarb archive for `corelib_imports` 0.1.3. The harness supplies
crate metadata while preserving the original 2024_07 edition and the dependency's
2023_10 edition. No test feature is enabled when building account classes.

The direct account takes a public key of 29 field elements in the NTT domain.
The signature contains 29 packed field elements for a short polynomial and
two salt words. The verifier decodes the canonical coefficients, derives the
message point, recomputes the polynomial product and tests the full squared norm.
The direct SHAKE profile uses the Falcon SHAKE-256 hash-to-point over the salt
and the 32-byte little-endian transaction hash. The 31-felt account encoding
differs from the compressed byte representation used outside Starknet.
The BLAKE2s variant uses its own counter-mode expansion. It needs a matching signer.
The hint variants include 29 extra field elements. They verify the claimed
product through a second forward transform and a pointwise equality check.

The 44 tests include four full calls to `verify`, four transactions exercising
the deployed test contract and 36 rejection cases. For each variant those
cases change the message, key and first packed coefficient group, exercise
noncanonical key and signature encodings, oversized salt, short key and short
signature, and either alter the product or append one to a direct signature.
The public account path performs a constructor, one call to `__validate__` and
a check of the return value. Its test-runner gas estimate includes deployment.
The verifier path includes fixture construction and assertions. This workload
does not measure actual transaction admission, fees or latency.

[oracle.py](oracle.py) derives all 512 roots from square roots of −1 and
evaluates each polynomial using Horner's rule. The SHAKE signature has
squared norm 29,666,975 and the BLAKE2s signature 27,616,781, below 34,034,726.
Both fail for the altered message. [differential.py](differential.py) adds two
independent Perseverance signer transactions from `snforge/tests/signers/vectors.cairo`.
For each it verifies the signature, rejects a one-bit digest change and compares
all 512 coefficients at each of three boundaries with a Python calculation
using hash expansion, Horner evaluation and the inverse DFT. It also checks
the hint against the computed product. The public API receives fully packed
values for the decision tests. These comparisons complement rule-specific
proofs and cannot establish an implementation-wide correctness claim.

## Compared with the integrated compiler

Both builds used one Rayon thread on an Apple M4 Max with macOS 15.3.1 and
Rust 1.97.1. [Raw captures](integrated/capture.json) pin the compiler trees,
binaries and input digests. A same-build control and two independent ABBA
sequences produced byte-identical logs for every repetition of a compiler.
The [compressed logs](logs) are stored once per SHA-256 digest. The figures
below compare upstream 5972a12ed with integrated 953a81ec1 including their
respective core libraries. No NTT-specific compiler change is included here.

| Verification or account test | VM steps | Estimated gas | Range checks | Memory holes |
|---|---:|---:|---:|---:|
| SHAKE direct | 413,816 → 363,225 | 60,358,508 → 53,728,218 | 72,617 → 59,068 | 7,015 → 7,498 |
| SHAKE hint | 313,023 → 257,618 | 50,176,838 → 43,012,998 | 65,953 → 51,672 | 9,490 → 9,961 |
| BLAKE2s direct | 205,778 → 195,878 | 23,004,380 → 21,902,990 | 25,266 → 23,707 | 6,169 → 6,526 |
| BLAKE2s hint | 104,985 → 90,271 | 12,822,710 → 11,187,770 | 18,602 → 16,311 | 8,644 → 8,989 |
| SHAKE direct account | 420,267 → 369,529 | 63,618,768 → 56,973,808 | 73,149 → 59,600 | 7,182 → 7,668 |
| SHAKE hint account | 319,474 → 263,922 | 53,437,098 → 46,258,588 | 66,485 → 52,204 | 9,657 → 10,131 |
| BLAKE2s direct account | 212,235 → 202,188 | 26,265,240 → 25,149,180 | 25,798 → 24,239 | 6,336 → 6,696 |
| BLAKE2s hint account | 111,442 → 96,581 | 16,083,570 → 14,433,960 | 19,134 → 16,843 | 8,811 → 9,159 |

The direct SHAKE verifier's own call frame including descendants takes
413,334 → 362,743 steps. The remaining 482 steps cover the harness and runner.
[review.py](review.py) charges each scoped step once to the outermost matching
operation, including recursive loop bodies. Entry and exit glue charged to the
caller, configuration and pointwise products stay outside the transform count.
The NTT fractions use the complete verification test denominator.

| Component | Stock | Integrated |
|---|---:|---:|
| One forward NTT | 15,630 | 14,600 |
| Inverse NTT | 129,047 | 127,446 |
| NTT share of SHAKE direct | 34.96% | 39.11% |
| NTT share of BLAKE2s direct | 70.31% | 72.52% |
| NTT share of SHAKE hint | 9.99% | 11.33% |
| NTT share of BLAKE2s hint | 29.78% | 32.35% |
| SHAKE hash-to-point | 230,942 | 187,061 |
| BLAKE2s hash-to-point | 22,852 | 19,671 |

The integrated SHAKE direct test still needs 221,179 steps if both transforms
are assigned zero cost and the rest is held fixed. The threefold stock target
allows at most 137,938. Keccak-f alone accounts for 154,818 steps. BLAKE2s
direct would have only 14,760 steps available for both transforms at the
threefold target with its other costs held fixed. This makes the inverse loop
a particularly valuable optimization target on BLAKE2s.

[Class identities](integrated/classes.json) include the Sierra class hash,
current BLAKE2s and legacy Poseidon compiled class hashes, SHA-256 file digests,
selectors and ABI checks. The default compiler libfunc list and maximum class
size checks were applied. The ABI and selectors match across both compilers.
Every measured positive case gained memory holes. The BLAKE2s direct class
also grew from 48,706 to 48,907 Sierra words despite shrinking from 47,832 to
46,723 CASM words. [Signer checks](integrated/differential.json) cover each
compiler separately.

## Compiler candidate b9d3ecdc0

The [loop specialization](../nttloops) preserves an invariant divisor across
the generated loop. The [candidate receipt](ntt/capture.json) uses the same
stock compiler and 44 cases. The [signed transactions](ntt/differential.json)
include 3,072 independent coefficient comparisons per compiler. Replaying
the same-code control and two ABBA comparisons gives the following
stock → candidate results.

| Direct case | VM steps | Estimated gas | Range checks | Memory holes |
|---|---:|---:|---:|---:|
| SHAKE | 413,816 → 358,037 | 60,358,508 → 53,086,538 | 72,617 → 58,044 | 7,015 → 7,498 |
| SHAKE account | 420,267 → 364,341 | 63,618,768 → 56,332,128 | 73,149 → 58,576 | 7,182 → 7,668 |
| BLAKE2s | 205,778 → 190,690 | 23,004,380 → 21,261,310 | 25,266 → 22,683 | 6,169 → 6,526 |
| BLAKE2s account | 212,235 → 197,000 | 26,265,240 → 24,507,500 | 25,798 → 23,215 | 6,336 → 6,696 |

Against stock, full SHAKE direct improves by 1.156× and BLAKE2s direct
by 1.079×. Both fall short of the 3× goal. The inverse NTT takes 122,258
steps, the forward NTT 14,600. Together these account for 38.22% and 71.77%
of the two direct tests. The inverse transform's split loop still takes
84,204 steps. The verifier's own SHAKE direct call frame costs 357,555 steps.

Compared with integrated 953a81ec1, all 5,188 incremental steps saved are
in the inverse transform. Exactly ten tests reached that path and each
also saved 641,680 gas units and 1,024 range checks with unchanged holes.
The other 34 cases match every recorded counter. Both hint classes match
the integrated artifacts byte for byte. Each direct class shrank by
14 Sierra words and 102 CASM words. [Class identities](ntt/classes.json)
identify the complete artifacts to load in the node.

### Assurance and deployment scope

The target is the default compiler and corelib with Sierra 1.10, ordinary
Starknet account ABIs, canonical packed coefficient inputs, and the compiler's
default libfunc list. SHAKE-256 direct is the primary verification profile.
The alternate BLAKE2s hash-to-point affects the message expansion only.
These classes use the existing Starknet 252-bit transaction hash interface.
A native Perseverance PVID 256-bit digest cannot be passed through this
interface by truncation. The generated contracts require a node supporting
the emitted Sierra and CASM. They are separate builds from the original
Perseverance 2.18.0 artifacts. The signer fixtures authenticate their pinned
messages, so new node transactions must be signed over their actual hashes.

The compiled class hashes were cross-checked with Cairo Rust and Starknet.js
10.8.0. The Sierra class hash uses Starknet.js. The deployed test contract
uses the runner's test features while the exported classes are separately
compiled from unmodified non-test sources. The class hashes do not attest
that those files have run in a node. The benchmark trusts the compiler's
source map, local VM and accounting, witness generation, upstream account
and fixture choices, and the mapping from scoped function names to phases.
The arithmetic proof in the loop round applies to its stated preconditions.
This round supplies execution and differential evidence for the selected cases.
It certifies neither the whole compiler nor the cryptographic scheme.

## Replay

From this directory, use Python 3.10 or later for the captured logs. This
step reads no external projects and builds no compilers.

```sh
python3 -B review.py integrated
python3 -B review.py ntt
python3 -B test_review.py
```

The printed columns are arm, steps, gas, range checks, holes, transform
steps and hash-to-point steps. The two final columns apply only to the
standalone verifier. The outer account trace has no nested syscall frames.

For a fresh build, set S, I and N to absolute paths of clean Cairo checkouts
at 5972a12ed, 953a81ec1 and b9d3ecdc0, respectively. Use the full revisions
in the two capture files. P and J point to local Perseverance and Jezero
Git checkouts containing the source pins. Install the locked dependencies
of Jezero's TypeScript bindings and populate Scarb's cache with the
corelib_imports 0.1.3 package pinned by Perseverance. The scripts use the
cached tar.zst file and require tar with zstd support. The Rust compiler
profile below follows the local build. These receipts compare deterministic
VM counters and are unsuitable for native compiler timing claims.

```sh
set -eu
W="$(mktemp -d)"
CACHE="$(scarb cache path)"
for tree in "$S" "$I" "$N"; do
  (cd "$tree" && CARGO_PROFILE_RELEASE_OPT_LEVEL=1 CARGO_PROFILE_RELEASE_DEBUG=0 \
    cargo build --release --locked -p cairo-test -p starknet-compile -p starknet-sierra-compile)
done
for round in integrated ntt; do
  candidate="$I"
  if [ "$round" = ntt ]; then candidate="$N"; fi
  dest="$W/$round"
  python3 -B capture.py "$S" "$candidate" "$P" "$J" "$CACHE" "$dest/bench"
  python3 -B differential.py "$P" "$J" "$CACHE" "$dest/diff" "$S" "$candidate"
  python3 -B export.py "$dest/bench" "$S" "$candidate" "$J" "$dest/export"
  python3 -B review.py "$dest/receipt" --store "$dest/bench" \
    "$dest/export/classes.json" "$dest/diff/differential.json"
  diff -u "$round/classes.json" "$dest/receipt/classes.json"
done
python3 -B bundle.py "$P" "$W/falcon512-accounts.zip" \
  "$W/integrated/receipt=$W/integrated/export/classes" \
  "$W/ntt/receipt=$W/ntt/export/classes"
```

The storage step deduplicates raw logs in this round's `logs/` by SHA-256.
The node handoff contains the 12 Sierra/CASM pairs grouped by compiler
commit, the fixture files, OpenZeppelin license and class manifest. Its
local path is `.work/falcon512-accounts.zip` and its SHA-256 is
`a0d5d5627b700411c26d7f37d6a9019796d3af04fc4dfb02d1f97633e46da6be`.
The bundle stays outside Git. Check individual class digests for portable
identity when zip compression libraries differ.
