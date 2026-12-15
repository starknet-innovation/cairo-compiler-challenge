# Cairo compiler challenge

Make Cairo programs cheaper to compile, run and prove while preserving their behavior.
This repository contains the benchmarks, Lean proofs and review evidence for
[Starknet Innovation’s Cairo compiler](https://github.com/starknet-innovation/cairo).
Compiler changes should be usable by [upstream Cairo](https://github.com/starkware-libs/cairo)
without a dependency on this repository.

The first round covers Cairo source through Sierra and CASM, execution in the Cairo test
runner, incremental analysis and a Scarb consumer. The long-term target is 100× on named
workloads. Each result needs a specific unit, workload and comparison boundary.
[Two-sided integer ranges](rounds/partition/README.md) · [Guarded loop arithmetic](rounds/induction/README.md) · [Incremental class selection](rounds/dependencies/README.md) · [Class size limits](rounds/targets/README.md) · [Unsigned ranges through functions and loops](rounds/calls/README.md) · [Pedersen requirements by entry point](rounds/builtins/README.md) · [Cross-branch integer ranges](rounds/global/README.md) · [Verified bounded arithmetic and product fusion](rounds/proof/README.md) · [Application execution and compiler optimization](rounds/flow/RESULTS.md) · [Incremental compilation and verified scalar rewrites](rounds/incremental/README.md) · [Falcon-512 verification](rounds/falcon/README.md) · [First review and measured tradeoffs](receipts/README.md) · [Review and adoption rules](REVIEW.md) · [Research targets](TASK.md) · [Pins](challenge.json)

## Signature verification experiments

[Compiler checkpoint 7526318d8](https://github.com/starknet-innovation/cairo/tree/7526318d82ebf6c3133770a516144dbaaff57a67)
collects the metered compiler, checked BLAKE chunks and constant sharing.
The measurements below are on the named individual revisions. The combined
tree has not been benchmarked. Two further pilots remain separate while work
is paused. [Typed collection inference](rounds/nttfields) and
[field factoring](rounds/fieldfactor) have incomplete qualification.


The [native SHRiNCS chain experiment](rounds/chainchunk/README.md)
compares the original account, the [portable decoder](rounds/packedcodec/README.md),
a new Sierra operation that runs on existing VM instructions and a separate
simulation of the proposed Perseverance instruction. See the [native
specification](rounds/chainchunk/SPEC.md), [forged-witness tests](rounds/chainchunk/adversarial)
and [node handoff](rounds/chainchunk/NODE.md). The [frame study](rounds/framefusion/README.md)
and [rank decoder](rounds/rankfusion/README.md) isolate earlier changes.
The [descriptor expansion](rounds/expandedchain/README.md) covers the
general checked interface.

The [metered compiler comparison](rounds/pqmetered/README.md) includes
Falcon account results with and without opt-in copy elimination. The
[Keccak comparison](rounds/keccakcompiler/README.md) isolates a subsequent
compiler change affecting SHAKE. The [transform bounds](rounds/nttranges/README.md)
are an external certificate.

* [SHRiNCS opcode audit and account costs](rounds/blakechain/README.md)
  separates results on today's VM from a proposed checked chain instruction.
* [Falcon-512 accounts and differential tests](rounds/falcon512/README.md)
  cover direct verification and the longer signatures that supply a product hint.
  [Loop specialization](rounds/nttloops/README.md) checks the divisor invariant.
* [Combined compiler](rounds/pqcombined/README.md) checks the class hashes and
  the independent [82-case verification benchmark](rounds/falcon/README.md).

## Published compiler and results

The [compiler’s main branch](https://github.com/starknet-innovation/cairo/tree/main)
combines Equinox with the branch arithmetic, editable buffer and mixed multiplication changes.
The [upstream comparison](rounds/stock/README.md) measures the earlier
[Equinox revision](https://github.com/starknet-innovation/cairo/tree/c8dca1b63e233152403504109340fd9989e9f4c2).
The [research checkpoint](rounds/adoption/CHECKPOINT.md) links each experiment to its
compiler revision, reproduction commands and known limitations.

## Quick start

Use macOS or Linux, Python 3.9+, Git, Cargo with a Rust toolchain compatible with Cairo
(tested with 1.97.1), Rust 1.100.0 through rustup for Scarb, and Lean 4.36.0.
Use a clean environment with standard release flags. Allow several GiB for build outputs.
The first build fetches locked dependencies and seeds Scarb registry metadata. All timed
Scarb builds use offline mode. The two compiler checkouts and build outputs stay under
the ignored workspace directory.

```sh
python3 challenge.py setup
python3 challenge.py cases
python3 challenge.py guard
python3 -m unittest discover -s tests
python3 challenge.py bench --candidate workspace/base --out results/control.json
```

Setup creates a detached baseline and a candidate at the same pinned commit. To start
from an existing fork instead, use the following on the first setup in a fresh workspace.

```sh
python3 challenge.py setup --source ../cairo-fork --revision fd1dc693e789bd136c11c3d5d8c9dedfca5fd194
```

Setup preserves existing checkouts. Use a new branch in workspace/candidate for compiler
changes or point bench and capture at a separate checkout with --candidate PATH.
The candidate must descend from the baseline. Bench requires clean committed source and
checks that the upstream benchmark sources match the pin. Use --core-only for a quicker
local comparison without Scarb. Keep this outside the downstream qualification series.

```sh
python3 challenge.py bench --out results/one.json
python3 challenge.py bench --out results/two.json
python3 challenge.py report results/one.json
python3 challenge.py qualify results/control.json results/one.json results/two.json
python3 challenge.py capture --out results/submission.patch
git -C workspace/base apply --check ../../results/submission.patch
```

Capture includes committed and staged changes relative to the pin. It replays the patch
into a temporary Git index and compares that tree against the intended source. Use
--compiler-only to omit a fork's research/ directory. Receipt paths and patches are
write-once. Refresh the baseline only as a reviewed infrastructure change.

## What the harness measures

| Boundary | Workloads | Evidence |
| --- | --- | --- |
| Cairo to Sierra | Bounded division, BLAKE2s, transfer decoding and branching | Wall time, CPU, peak process RSS, serialized text size and digest |
| Sierra to CASM | Same three programs, gas checks enabled | Wall time, CPU, peak process RSS, assembly text size and digest |
| VM | Boundary division, 256 modular steps, 64 BLAKE2s hashes, transfer batch, truncated input | Assertions and exact panic, runner gas estimates, steps, memory holes, reported builtins |
| Incremental analysis | Pinned upstream ls_reexec, two structural edits and two comment edits | Re-executed queries, file_content counts and whole-harness costs |
| Scarb | One and four threads, fresh build, repeat build, add division module, clean rebuild of edited source | Time, CPU, RSS, artifact sizes, raw hashes and reproducibility |
| Formal methods | Both reviewed u32 / 12289 division lowerings | Lean arithmetic theorem and exact CASM template acceptance |

Each series runs A, B, B, A. Each timing includes process startup. The standalone tools
use one Rayon thread. Peak RSS comes from wait4 and is reported in bytes. Text sizes
measure the emitted files. VM gas is the standalone runner's estimate. No network fees,
prover throughput or deployed class hashes are inferred from these measurements.

Scarb v2.22.0 is built twice from an immutable tag commit. The judge patches Cargo
resolution to the corresponding local Cairo crates, checks their manifest paths and the
resolved lock digest, and compares embedded corelib Cairo sources to the arm's checkout.
The locked adaptation includes Salsa 0.28.7 required by the pinned compiler.
Scarb release builds use LTO off and 16 codegen units on both sides. The consumer uses
Scarb's dev profile. The first compile starts with a fresh target and standard library
cache. Only registry metadata is shared. The edit rebuild must agree with a separate
clean target. CASM must match byte for byte within an arm. Sierra JSON may rename numeric
declaration IDs consistently across all references. Raw hashes are also retained.

The review screen reports regressions even alongside improvements. It exits nonzero on
a repeated regression or no repeated improvement. Every signal needs independent review.
The receipts are local evidence from trusted source. They are unsigned. Report recomputes
the comparison and checks the current judge identity and formal guard.

## Fixture provenance

The workloads are generated here from small deterministic rules. Transfer i moves 32
from balance i to 7 for i in 0..63 when funded. Truncation must panic with the expected
payload. The hash reference uses Python hashlib over 32 zero bytes, then the previous
digest, for 64 iterations with little-endian words. The residue recurrence starts at 17
and repeats (65537x + 23) mod 12289 for 256 iterations. Independent checks live in
[tests](tests/test_judge.py). The CASM templates come from compiling division.cairo
with the pinned control and the first research candidate. The Scarb lock patch was
generated in a disposable tag checkout using local Cargo patches for the matching Cairo
crates and a targeted Salsa update. The Scarb and Cairo sources retain their upstream
licenses.
