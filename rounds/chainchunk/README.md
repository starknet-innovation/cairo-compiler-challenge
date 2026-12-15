# Checked fixed-length BLAKE2s chains on the current VM

Before measurement. Compare the 5972a12ed stock account and the
[portable frames](../framefusion) against a compiler based on 5dc08c62a.
Fuse consecutive regular WOTS and guard steps inside one Sierra operation
with a fixed iteration count in 1..8. Emit one native finalization per
step and explicitly constrain every division witness. Keep absorption,
the exceptional modulus and zero length behavior in ordinary Cairo.
Expect fewer loop and representation conversions. Check for deployed
class growth, extra holes, range checks and gas. No VM extension or new
hints are allowed. A new Sierra ID still requires compiler and allowlist
support. Preserve the ABI, selectors, raw messages and decisions on the
Jezero corpus. Use the general descriptor experiment separately for
untrusted callers. Compare VM counters, not proving or node timings.

## Result

Compiler [patch](chunk.patch) ac82ce2902495d33c6eabc4f0b6adadf30314fce
is based on 5dc08c62a. The [Sierra and CASM specification](SPEC.md)
explains the grouping, checks, AP and costs. Jezero 43eb5c4cd supplies
the account and signatures. Measurements use an M4 Max, macOS 15.3.1,
Rust 1.97.1, release opt-level 1, one Rayon thread. Two ABBA sequences
per chunk variant compare a full 20-case suite with upstream 5972a12ed,
with an additional initial control. Counters include test setup, deployment,
validation and assertions. Gas is the runner estimate. The frame and codec
controls are from the linked prior rounds. All six [class pairs](classes.json)
are different. No node timings, live fee or proving claims follow.

| Validation | Steps | Estimated gas | Range checks | Holes | CASM words |
|---|---:|---:|---:|---:|---:|
| Stock | 462,057 | 61,744,950 | 82,814 | 16,443 | 45,074 |
| [Portable frames](../framefusion) | 258,087 | 36,652,455 | 39,027 | 8,059 | 53,844 |
| [Portable packed codec](../packedcodec) | 255,675 | 36,333,135 | 38,807 | 7,499 | 56,930 |
| Native chunks | 216,436 | 32,344,925 | 34,526 | 5,383 | 56,293 |
| Native chunks with packed codec | 214,024 | 32,025,605 | 34,306 | 4,823 | 59,379 |
| Dynamic extension simulation with packed codec | 62,214 | 39,548,543 | 10,208 | 1,275 | 52,524 |

The combined native class saves 53.7% of steps and 48.1% of estimated
gas against stock. Only the last 41,651 steps of savings relative to
the portable codec come from using the new libfunc and its Cairo wrapper.
It adds 2,449 CASM words. On the isolated special-radix guard the wrapper
adds 251 steps, 18 range checks and 26,160 estimated gas versus either
matching portable control. The packed decoder also retains its separate
[route-test regression](../packedcodec). All four accepted signatures
execute exactly 2,262 native finalizations. Validation still spends 211,762
steps outside them. The other three verification tests use 217,307 to
220,272 steps with the packed variant.

Only the first three rows pass the default libfunc list. Both native
chunk classes recompiled to identical CASM after extending the audited
list by exactly the new ID. The simulator uses a different proposed
instruction and conservative charge. Even it misses 36k by 26,214 steps.

## Assurance

[Chunk.lean](Chunk.lean) proves the field checks imply unique divmod
values, recovers the zero-tail frame, proves equivalence to repeated
single compressions, and establishes composition and remainder scheduling.
The earlier [chain proof](../blakechain/assurance/Chain.lean) supplies
the reference semantics. This assumes native finalization, typed memory
and the caller's regular-step precondition. The compiler and complete
account are outside the proof. [VM injection tests](adversarial) run the
actual emitted bodies from both classes, covering all 45 division sites
in each. Each passed 15 honest controls, rejected 270 forged witnesses
and separately rejected 270 static mutations. The challenge also runs
156 additional boundary tests per account. The [observations](observations.json.gz)
retain one copy per identical suite with per-sample log digests in the
[receipt](results.json). The observer compares all 9,048 retired frames
and outputs per arm to an independent Jezero oracle and Python hashlib.
The six affected compiler crates passed 350 release library tests,
rust_fmt and targeted Clippy.

## Reproduction

Run from here with the pinned opcode workspace O, compiler F, Jezero
checkout J and fresh output directory K. Build F as in the parent
round, with cargo build --locked --release -p cairo-test -p starknet-compile
-p starknet-sierra-compile and no target-specific extension. The full
run assumes the stock and framefusion inputs and drivers are in O.
Supply K/codec from the packedcodec comparison. Use a fresh destination
for the bundle. See [node guidance](NODE.md).

```sh
python3 -B review_chunk.py
python3 -B ../blakechain/link_audit.py "$F" "$K/final-tools"
python3 -B capture_chunk.py "$O" "$J" "$F" "$K/final-tools" "$K/capture"
python3 -B ../packedcodec/compare.py "$O" "$J" "$K/codec" "$K/codec-results.json"
python3 -B handoff.py "$O" "$K/capture" "$K/codec" "$J" "$K/handoff.zip"
python3 -B review_chunk.py "$K/handoff.zip"
```

The local shrincs-native-chunks.zip SHA-256 is
77caa37679fd2ca4b226403a858ccbde9c165f1249f94d463d445cdd4ce1a9c8.
