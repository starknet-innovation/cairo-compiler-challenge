# Keccak permutation in Falcon SHAKE-256

## Plan before measurement

Profile the pinned 44-case Falcon project unchanged. Compare the metered
compiler 5dc08c62a and an experimental compiler with the same release
configuration on this host. Focus on Keccak-f[1600] in SHAKE-256. Check if
bounded division gives a nonoverflowing sum, or if structural obligations
such as casts and masks can be discharged from typed IR with complete
proofs. The 64-bit lane width in a source comment is not a checked fact.
Keep all unknown and overflowing paths, all panic behavior, and all
witness checks. Do not rely on external Cairo code or VM changes.

Measure full probes, not only kernels. Keep BLAKE2s probes as negative
controls. Distinguish VM steps, estimated gas, range checks and holes.
Preserve unproductive experiments. Require arithmetic proof, adversarial
boundaries, actual before/after code, signer and class checks for any
successful candidate. A reduction to one subregion cannot by itself
deliver the requested whole-verification 3×.

## Outcome

The candidate is local compiler commit `4833b7ac0dd52450e6fb45605f7a2cbdb86333a7`,
branch `perf/checked-constant-sharing`, parent
`5dc08c62ab1aa82dae189f4433342c710b54ce2e`. Its [patch](share.patch)
matches the measured worktree byte for byte. See [commit evidence](commit.json)
and [class hashes](measured/classes.json). The separate handoff
`workspace/node-handoff/falcon512-keccak.zip` has SHA-256
`88a93a6b58c3d842fb1d1ab666b4d3b8be6034b3f375f21b470d156c1dd84ce9`.

Two A/B/B/A sequences on Apple M4 Max, one Rayon thread, release opt-level 1,
same 37 source files. Values compare the metered baseline to this isolated
compiler change. The stock reference appears separately in the previous
[metered round](../pqmetered/HANDOFF.md). All full verifier probes include
test overhead, and account probes include setup and deployment.

| Probe | Steps | Estimated gas | Range checks | Holes |
| --- | ---: | ---: | ---: | ---: |
| Keccak-f inside full SHAKE | 154,818 → 149,634 | — | — | — |
| SHAKE direct | 345,029 → 339,845 | 51,785,738 → 51,267,338 | 58,044 | 7,498 |
| SHAKE hint | 257,618 → 252,434 | 43,012,998 → 42,494,598 | 51,672 | 9,961 |
| SHAKE direct account | 351,333 → 346,149 | 55,031,328 → 54,512,928 | 58,576 | 7,668 |
| SHAKE hint account | 263,922 → 258,738 | 46,258,588 → 45,740,188 | 52,204 | 10,131 |
| BLAKE2s direct | 177,682 | 19,960,510 | 22,683 | 6,526 |
| BLAKE2s hint | 90,271 | 11,187,770 | 16,311 | 8,989 |

All 44 cases passed in all eight runs. Eleven SHAKE cases saved 5,184
steps and 518,400 estimated gas each. The other 33 cases kept all counters.
No test changed builtin use, holes or syscall counts. All eight signer
checks passed across two builds. The independent oracle checks 3,072
coefficients per build and both accepted and rejected transaction hashes.
Both SHAKE classes remove 12 Sierra words and 48 CASM words. Both BLAKE2s
classes are byte-identical. ABI and selectors are stable. Both compiled
hash schemes agree in Rust and Starknet.js. SHAKE direct improves 1.50%
versus the parent, leaving substantial work to reach the 3× goal.

## Mechanism and trust boundary

After constant division specialization the 29 rotate sums already use
bounded addition. Removing the preceding felt-to-u128 conversion or
assuming every output is below 2^64 would break the unrestricted u128
case. The [Lean counterexamples](Materialize.lean) show a failing product
cast and a successful cast whose rotated sum exceeds the complement mask.

The Sierra generator previously stopped constant sharing at any branch.
Now it can store a freshly defined immediate once before a sequence of
checked consumers. Every consumer must require a stored operand. There is
at most one outstanding copy, no unknown AP change, no local alias, and
every side exit must drop the retained alias immediately after alignment
and any other drops. Calls, unresolved labels, incomplete final consumption
and over-budget scans fall back. This changes no arithmetic or verifier
checks. Programs observing gas and near-exhaustion execution can still
differ as code costs change.

In the unique Keccak round both class pairs reduce mask stores from 25
to 1. Across 216 rounds this accounts for all 5,184 saved steps.
[The extractor](extract.rs) decodes Sierra embedded in actual contract
files. [The structural check](build_classes.py) compares generic operation
names, operand and result IDs and branch destinations after removing only
those mask stores. It does not prove the Rust matcher or the full CASM.
Lean proves that arbitrary stack growth with known offsets preserves
access to a single stored word, consumer effects and early exit under the
modeled conditions. The proof excludes gas, resource exhaustion and the
compiler's mapping of types and stack cells. The Rust tests check alias,
immediate, revocation and side-path guards. [Cairo boundary tests](guards.cairo)
exercise both successful and first, second and final failing subtractions.

## Replay

From this directory run `python3 -B review_round.py` with Lean 4.37 and
Python 3. The offline replay checks pinned logs, signer results, the
structural receipt and recorded class metadata. To recapture from scratch,
prepare two detached worktrees A and B at the **parent**, apply only
`share.patch` in B, and keep B uncommitted for patch identity. Use
the [metered setup](../pqmetered/REPLAY.md) for the pinned project SRC,
Jezero J, signer differential project TX, and baseline class directory
PREV ending in `classes/default`. OUT is an empty scratch directory.
RUSTCHECK points to the baseline Rust compiled-hash checker. DEPS is
the release deps directory with compatible CLASSES and SERDE rlib paths.

```sh
export CARGO_BUILD_JOBS=2 CARGO_PROFILE_RELEASE_OPT_LEVEL=1 CARGO_PROFILE_RELEASE_DEBUG=0
export RAYON_NUM_THREADS=1 RUST_MIN_STACK=67108864
for tree in "$A" "$B"; do
  (cd "$tree" && cargo build --locked --release -p cairo-test -p starknet-compile -p starknet-sierra-compile)
  "$tree/target/release/cairo-test" -s --print-resource-usage "$PWD/guards.cairo"
done
(cd "$B" && ./scripts/rust_fmt.sh --check && cargo test --locked --release -p cairo-lang-sierra-generator --lib && ./scripts/clippy.sh --release --locked -p cairo-lang-sierra-generator)
rustc --edition=2024 extract.rs -L "dependency=$DEPS" --extern "cairo_lang_starknet_classes=$CLASSES" --extern "serde_json=$SERDE" -o "$OUT/extract"
python3 -B measure_round.py "$A" "$B" "$SRC" "$TX" "$OUT/matrix"
python3 -B build_classes.py "$A" "$B" "$SRC" "$J" "$PREV" "$RUSTCHECK" "$OUT/extract" "$OUT/class"
cp "$OUT/class/classes.json" "$OUT/matrix/"
python3 -B review_round.py "$OUT/matrix"
python3 -B package_round.py "$METERED_ZIP" "$OUT/class/classes/B" "$OUT/falcon512-keccak.zip"
```
