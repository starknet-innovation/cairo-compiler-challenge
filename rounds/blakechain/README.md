# SHRiNCS BLAKE2s opcode audit and checked chains

Plan before measurement. Compare frozen upstream 5972a12ed, integrated
953a81ec1 and a checked chain candidate on Jezero 43eb5c4cd with the
same BLAKE2s feature, reference inputs, test setup and acceptance
assertions. Count dynamically executed native opcodes separately from
total steps, range checks, holes and gas estimates. Compare to an
independent reconstruction of the verifier frame sequence. Preserve
rejection behavior, ABI, word bounds, address order and truncation,
including the special modulus. Report class hashes separately from test
programs. The hypothesis is that repeated frame construction and checked
reduction dominate costs. Aim for at most 36k validation steps and report
any shortfall. Keep proposed VM changes separate from executed CASM.

## Follow-up plan

Combine the wire decoder and fixed-depth digit selection with the
chain experiment. Then specialize the two- and three-input hash frames
to remove array construction and popping. Preserve all four ordered
reference traces, invalid test cases, ABI and selectors. Measure each
step and class-size tradeoff separately. No VM code is supplied to a
network. Keep stock as the original reference and separate reductions
requiring a modified workload from compiler-only comparisons.

## Opcode audit

[Stock and integrated receipts](audit.json) come from Cairo VM 4.0.0 on
Apple M4 Max, macOS 15.3.1, Rust 1.97.1, one Rayon thread. The observer
uses the same compiled test program twice. First it reconstructs each
retired instruction at the VM's relocated PC and reads operands using
that entry's AP and FP. Then the ordinary test runner executes all 20
tests with gas enabled. Each of four valid inputs retires 2,262 native
BlakeFinalize instructions, with the correct IV, counter 64 and 16-word
message. Every observed digest equals hashlib BLAKE2s. Concatenating
the messages in execution order matches the [RV64 oracle](assurance)
byte for byte. This covers all 9,048 compressions on these four inputs.
The test program includes setup, constructor, invocation and assertions.
The account build excludes test features and has different PC offsets.

For the reference account test on 953a81ec1, the four instruction sites
relative to the test body are PC 20528 (483 guard), 46742 (1,511 single),
47140 (176 absorbing) and 22757 (92 other). The native instructions
account for 0.62% of steps. The other **362,366 steps** are 99.38% of
the total, well above the requested 10% ceiling. The three chain loop
bodies use 192,167 steps including compression. Removing every one
of those instructions in isolation would leave 172,461 steps. Other
costs include 74,474 in the codec and 31,410 in WOTS rank handling.

## Validation results

The first three rows use the current VM. The remaining four use a
[simulation](simulator/prepare.py) of the proposed [interface](SPEC.md).
Each comparison repeats stock then two ABBA sequences, with matching
counters on all 20 tests. Gas is the Cairo test runner estimate. The
last two columns are serialized on-chain class sizes in words.

| Account build | Steps | Gas | Range checks | Holes | Sierra | CASM |
|---|---:|---:|---:|---:|---:|---:|
| Stock 5972a12ed | 462,057 | 61,744,950 | 82,814 | 16,443 | 35,055 | 45,074 |
| Integrated 953a81ec1 | 364,628 | 49,637,760 | 55,999 | 14,018 | 32,109 | 35,588 |
| [Portable source changes](portable.json) | 285,578 | 40,179,386 | 43,509 | 9,623 | 35,295 | 42,006 |
| [Experimental chain](simulated.json) | 170,022 | 52,744,478 | 27,369 | 7,824 | 30,638 | 34,996 |
| [Plus six-probe WOTS](ranks/first.json) | 154,491 | 50,986,448 | 24,431 | 7,897 | 31,152 | 37,200 |
| [Plus wire decoder](ranks/mix.json) | 98,949 | 44,227,863 | 16,284 | 3,161 | 34,131 | 40,146 |
| [Plus fixed pair frames](frames/paired.json) | 90,972 | 43,285,174 | 14,879 | 3,336 | 34,727 | 41,418 |

The portable class runs 2,262 individual native finalizations with the
original Cairo chain logic. It combines the [decoder](codec), the
[rank search](ranks) and [pair frames](frames/prepare.py).
Its savings include source edits. The current compiler alone saves
97,429 steps against stock. All these workloads keep the original
signature format, public ABI and selectors. Some negative cases acquire
more memory holes. For example, the [decoder study](codec/README.md)
reports 3,243 to 5,578 holes on the canonicality rejection test.

[Compiler commit 2fe2f19ae](compiler.patch) on 953a81ec1 implements the
experimental Sierra signature, one new temporary pointer, assembly and
gas accounting. Only the Cargo feature `perseverance-blake-chain` enables
emission. The default audited Starknet allowlist excludes this operation.
The [account adaptation](native.patch) targets BLAKE2s only. This is
an explicit primitive, with no automatic rewrite of arbitrary loops.

The experimental backend uses **one dispatch per chain**. Its simulator
runs exactly n compression transitions inside that dispatch. It does not
retire n ordinary BlakeFinalize instructions for those chains. On the
reference input there are 177 dispatches (seven empty), 2,170 internal
compressions and 92 ordinary BlakeFinalize instructions. Removing zero
length calls or charging a different number of transitions changes the
cost model. The static upper bound charges 53 Blake tokens per dispatch,
which explains why the simulated chain alone raises estimated gas by
3,106,718 over the integrated compiler. Production pricing and proof
constraints are open. The 90,972 result is 5.08× against stock and
4.01× against the integrated compiler. It misses 36k and 15k.
No block admission, proving, latency or throughput measurement is implied.

## Assurance and replay

* [Chain.lean](assurance/Chain.lean) proves equality to n applications
  of a fixed final compression function using valid typed immutable
  inputs and checked witnesses. [Mutation tests](assurance/proof.json)
  reject 34,511 bad witnesses and inputs. [Simulator tests](simulator/rejected.json)
  reject nine malformed descriptors and accept a zero-length identity.
  The native hash, compiler, VM, OS and AIR are outside the Lean theorem.
* [Search.lean](ranks/Search.lean) proves that each descending probe
  halves the interval containing a valid rank bin. [The table check](ranks/check.py)
  covers 508,909 interval endpoints on both exact table families.
  [Pair.lean](frames/Pair.lean) checks header and packing arithmetic.
  See also the [codec proof and controls](codec).
* [Captured observations](executions.json.gz) retain the test logs,
  summary histograms, individual simulated descriptor inputs, results
  and remaining single-compression frames. The offline reviewer recovers
  native frame and output digests from the independent oracle, replays
  simulator calls, checks the entire frame sequence, validates sample
  identities and runs the Lean checks. The raw VM trace extraction is
  trusted. A fresh capture needs the tools and source pins below.

Run from the challenge root with Python 3.12+, Lean 4.36.0 through elan
and a Jezero checkout containing 43eb5c4cd. No network is required for
review once these are installed.

```sh
python3 -B rounds/blakechain/review.py "$J"
python3 -B rounds/blakechain/prepare_sources.py /tmp/new-blake-inputs "$J"
```

For a fresh build install Jezero's locked TypeScript dependencies,
Rust 1.97.1, the Cairo dependencies and the exact cairo-vm 4.0.0
registry archive. Set FORK to a Cairo checkout with stock and 953a81ec1,
and J to the Jezero directory. Both must be absolute paths. Choose a
new directory outside any other worktree. The script verifies the
patched compiler tree, generates a private simulator from the pinned
source, and checks the [class manifest](classes.json). The compiler
build uses Rust opt-level 1 consistently to limit build time. No host
performance conclusion is drawn.

```sh
export J FORK
bash rounds/blakechain/reproduce.sh /tmp/new-blake-replay
```

The generated ZIP includes public vectors, Sierra and CASM JSON,
class hashes and invocation instructions. The four experimental classes
require an independently implemented matching VM, OS, allowlist and
AIR. The local simulator must never be used for consensus.
