# Combining checked BLAKE chains and inferred loop divisors

Before measurement, merge the two compiler changes in isolation from other
work. Compare exported Sierra and CASM byte for byte with the individual
rounds. Recheck all seven SHRiNCS variants at their appropriate pins and
the four candidate Falcon profiles. The changes are expected to be
independent on these inputs. Preserve the original comparisons if there
are differences and investigate before reusing their measurements.
Check that the opt-in chain cannot be emitted on default builds.

Also run the newly published 82-case OpenZeppelin stage harness on stock
and the combined compiler, with the same pinned verifier, drivers, fixture
and ECDSA guard, twice in ABBA order. Report hint gas and direct verification
costs after subtracting fixture construction. Check whether the savings
survive this comparison and report regression or no change per profile.
Keep account tests and standalone verification separate.

The first check rejected the unchanged SHRiNCS source because both class
hashes changed. Treat this as a new compiler arm. Capture all class pairs,
rerun the changed programs against the original stock using the existing
frame and acceptance tests and preserve the isolated receipts.

Finally add the [checked span copy](../spancopy) candidate, retaining
the first merge. Check the classes against the earlier merge for SHRiNCS
and the span-only compiler for Falcon, and rerun the 82-case control
against stock. Expect no additional savings on SHRiNCS. The expected
Falcon change is restricted to the inverse transform of direct validation.

## Results

All runs used the same Apple M4 Max, Rust 1.97.1 and one Rayon thread.
The first merged tree is `017d0edec` and the second is `9660ffa9d`.
Both include the opt-in extension for testing. The original upstream
compiler is `5972a12ed`. Only classes that explicitly call the new
primitive need the proposed VM support.

The [first comparison](comparison.json) shows that three SHRiNCS
classes change with the addition of the loop divisor pass. The largest
portable source changes already remove the relevant operation. On the
three affected account tests each reduction is 41 steps, 7,500 estimated
gas and 20 range checks, with identical hole counts compared to each
corresponding [isolated result](../blakechain/README.md). In each run all
four accepted inputs matched the original ordered BLAKE2s frame sequences.
The measured tests include constructor and assertion overhead.

| SHRiNCS | VM steps | Estimated gas | Range checks | Holes |
|---|---:|---:|---:|---:|
| Stock | 462,057 | 61,744,950 | 82,814 | 16,443 |
| [Original source with merged compiler](integrated.json) | 364,587 | 49,630,260 | 55,979 | 14,018 |
| Portable source | 285,578 | 40,179,386 | 43,509 | 9,623 |
| [Simulated chain](chain.json) | 169,981 | 52,736,978 | 27,349 | 7,824 |
| [Simulated chain plus rank](rank.json) | 154,450 | 50,978,948 | 24,411 | 7,897 |
| Simulated plus decoder | 98,949 | 44,227,863 | 16,284 | 3,161 |
| Simulated plus fixed pairs | 90,972 | 43,285,174 | 14,879 | 3,336 |

The [second comparison](span-comparison.json) matches the first merge on
all six SHRiNCS exports and the [span compiler](../spancopy/README.md) on
all four Falcon exports, including the file SHA-256 digests. The account
receipts measure each variant on the compiler from its own round. Matching
account artifacts do not establish identical compilation of other programs.

The [Falcon stage benchmark](../falcon) ran in ABBA order twice on each
merge. Every one of its 82 tests passed. Costs below subtract setup, unlike
the standalone verification tests and the account tests. Each column
compares stock to the final merge. Gas is the runner estimate.

| Verification | Steps | Gas | Range checks | Holes |
|---|---:|---:|---:|---:|
| BLAKE2s hint | 104,843 → 90,129 | 12,808,540 → 11,173,600 | 18,601 → 16,310 | 8,643 → 8,988 |
| SHAKE hint | 312,881 → 257,476 | 50,162,668 → 42,998,828 | 65,952 → 51,671 | 9,489 → 9,960 |
| BLAKE2s direct | 205,572 → 182,774 | 22,983,810 → 20,433,830 | 25,265 → 22,169 | 6,168 → 6,525 |
| SHAKE direct | 413,610 → 350,121 | 60,337,938 → 52,259,058 | 72,616 → 57,530 | 7,014 → 7,497 |
| ECDSA | 187 → 187 | 31,475 → 31,475 | 6 → 6 | 0 → 0 |

The direct tests save 7,710 steps apiece from the second merge. The hint
and ECDSA costs are unchanged between merges. Memory holes rise against
stock on Falcon. No node fees, throughput or proof timings were measured.

## Replay

From the repository root use `python3 -B rounds/pqcombined/review.py`.
Run the isolated reviewers too for the arithmetic, coefficient and frame
checks. The records assume honest raw observations.

For a fresh comparison apply the chain and loop patches on 953a81ec1,
and add the span patch for the second tree. Build each using the opt-in
recipe in [reproduce.sh](../blakechain/reproduce.sh). Use the inputs of
the two isolated rounds and fresh output paths. The [linker](link_stage.py)
links the published Falcon driver to each tree's cairo-test dependency
graph at opt-level 1. Use it on the stock and candidate paths before the
two [Falcon runs](../falcon/README.md), passing the corresponding directory
names as baseline and candidate. The [class check](compare.py) takes the
compiler directory, observer export binary, Jezero and Perseverance
checkouts, Scarb cache, scratch directory and output receipt. The optional
[recheck](recheck.py) can resume comparison with the isolated span receipt
using the second tree, its scratch directory and Jezero. The [capture](capture.py)
takes a root containing exports, adapter/client and sim, Jezero, stock,
the first merge, stock observer directory, candidate export binary and
the receipt directory. Use the [original chain runner](../blakechain)
for the simulator setup, copying in the first merged tree. The
[packager](package.py) takes its parent directory containing merged,
stock and main, the integrated 953a81ec1 checkout, Jezero and a new ZIP path.
