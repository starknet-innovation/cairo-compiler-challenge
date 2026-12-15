# WOTS inverse rank tables

Plan before measurement. Start at the checked descriptor experiment's
[paired source](../blakechain/frames/paired.json) and keep the same
observer, compiler, inputs and simulation. Only the two WOTS source
files may change. Expect fewer dynamic comparisons from a precomputed
inverse CDF with a checked answer and bounded fallback. Require strict
rank acceptance, exact digits and carried remainders, ABI, all four
ordered HASH transcripts and unchanged malformed-signature verdicts.
Check table and bin boundaries, code growth, unfavorable inputs and
all resource counters. Do not assume a VM hint or any extra witness.

Second candidate before measurement. The 256-bucket inverse index
cuts comparisons but adds constants and still needs a slow path.
Try a fixed binary decision tree over one checked 64-element window
for each digit, preserving the same six comparisons. This removes
dynamic lookup checks and keeps the search worst case bounded.

Third candidate before measurement. Keep inverse buckets. Limit branch
padding by using a rolled fallback on tail bins. Replace split binary
search with nine checked probes over 512 padded cumulative values.
Expose the right count as a difference of adjacent CDF cells, including
a zero immediately before each last row. Compare both resource vectors.

## Result

The accepted pilot is `chunk256`. The existing chain simulator on Apple
M4 Max (macOS 15.3.1, Rust 1.97.1) reproduced the following full-run
counts across stock interleaving and a direct paired, candidate,
candidate, paired comparison. Only the two WOTS files change from paired.
Stock includes the other changes between the original unmodified verifier
and this experiment, so compare paired against candidate to isolate rank
decoding. Estimated gas uses the experimental instruction schedule.

| Input | Arm | Steps | Gas estimate | Range checks | Holes |
|---|---|---:|---:|---:|---:|
| Validate | Stock | 462,057 | 61,744,950 | 82,814 | 16,443 |
| Validate | Paired | 90,972 | 43,285,174 | 14,879 | 3,336 |
| Validate | Candidate | 85,022 | 42,619,434 | 13,956 | 3,127 |
| Message 1 | Paired | 90,965 | 43,213,604 | 14,901 | 3,008 |
| Message 1 | Candidate | 86,000 | 42,658,474 | 14,153 | 2,785 |
| Message 5 | Paired | 91,007 | 43,208,647 | 14,909 | 2,906 |
| Message 5 | Candidate | 85,753 | 42,621,367 | 14,115 | 2,680 |
| Message 8 | Paired | 90,840 | 43,208,907 | 14,870 | 3,025 |
| Message 8 | Candidate | 85,139 | 42,571,387 | 13,994 | 2,819 |

Validation saved 5,950 steps (6.5%). Trace entries in the WOTS namespace
fell from 15,879 to 9,450. Inlining changes function attribution, so the
full-run delta is the more reliable figure. Sierra grew from 34,727 to
38,720 words and CASM from 41,418 to 46,373. The inherited experimental
`blake2s_chain` remains rejected by the default libfunc list. This round
adds no hint or opcode, and provides no production gas or proof estimate.

- Sierra `0x1a68ff066ba1efa846dd5e991a5385b9dd7393d4b3cfed2d93141ecf848a5f8`
- Compiled `0x7817c8566a18fd7b5152c2d0f6908f28246d1f682174060b93121b23bbd80ea`

## Why it works

For each remaining row of size 2 through 10 the generator stores up to
256 positions. Entry j is the first cumulative value reaching j × unit
+ 1, where unit is the ceiling of the total row mass divided by 256.
For a positive target t, the entry at floor((t−1) / unit) cannot lie past
the first cumulative value reaching t. Read that position, then its
successor if needed. If both miss, perform exactly the previous six probes
in two passes of three. This fallback avoids long sparse-tail scans. At
two digits remaining, each feasible pair has one rank, so subtract the
rank directly from the largest possible final digit.

Each split array is padded to 512 values by repeating its final count.
Nine checked probes count how many cumulative values do not exceed the
rank after the existing out-of-range rejection. The right count always
uses row 10 or 11 with an in-range sum, so it is an adjacent difference
after inserting the missing row 11 zero. Only row metadata 2 through 10
is used. There is no caller-supplied position or witness. The constant
tables and their validation form part of the trust boundary.

[Rank.lean](Rank.lean) proves bucket selection, index bounds, final
pair decoding and nine-step split selection. [Composition.lean](Composition.lean)
connects the selector to the prior six-probe proof, establishing the
absolute position, digit and residual bound. Its monotone CDF is one
row extended by zero and its final mass on either side. The implemented
padding covers every accessed probe. These are mathematical proofs under
explicit table and rank invariants. They do not cover the compiler or VM.

[check.py](check.py) builds counts independently by convolution. It
checks 4,571 bucket certificates, 504,144 digit interval endpoints,
4,765 final pairs and 3,382 split endpoints. Two displaced table
entries fail certification. Both Cairo arms also passed the 20 original
tests and 56 additional cases each, including 24 rank and digest
rejections, 28 arrays from an independent decoder and four last valid
digests. The four original accepted signatures replayed all 2,262 frames
each in order. Raw edge cases in [controls.json](controls.json) show
the tradeoff. For example layer 0 rank 0 grew from 4,272 to 4,458 steps
while its middle rank fell from 4,285 to 2,703. An extreme valid rank can
exercise the fallback repeatedly. The four measured signatures supply
neither a worst-case bound on steps nor a population average.

## Earlier experiments

[pilots.json](pilots.json) records single-pass observations and generated
source hashes. The first 256-bucket version reached 85,905 steps but
10,940 holes. Moving constants into local variables, forcing inlining and
combining tables left over 10,000 holes. Destructuring fixed windows
of 64 or 16 values reduced steps only to 89,142 or 88,232. Rolling
the fallback lowered holes to 3,171. Adding split probes reached 85,126
steps. Moving the loop to the common path worsened this to 87,010.
Grouping probes in threes on the fallback path gave the selected
85,022 steps. [results.json](results.json) contains the repeated receipt.

## Reproduce

With the existing paired source, pinned binaries, workspace and Jezero
checkout used by [the parent experiment](../blakechain), run from this
directory. Use fresh output directories. The standalone generator accepts
a paired derivative carrying independent frame changes.

```sh
export RAYON_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
O="$(cd ../../workspace/chainrun/opcode && pwd)"
J="$(cd ../../../starknet-zig && pwd)"
T="$(mktemp -d)"
python3 prepare.py "$O/paired" "$T/example"
sh lean.sh
python3 check.py "$O" >"$T/controls.json"
cmp controls.json "$T/controls.json"
python3 compare.py "$O" "$J" "$T/run" "$T/results.json"
```
