# Preserve 32-bit words between SHRiNCS frames

Plan before measurement. Start from the paired candidate on Jezero
43eb5c4cd. Keep five-word nodes through adjacent guard chains and
pair hashes, share address words and prepare headers once when safe.
Avoid packing a node into u256 only to decode it again. Keep all checks
on externally supplied bytes, the signature format, indices, special
radix and compression order unchanged. Compare against the paired
experiment and stock 5972a12ed on all four accepted cases and the
negative tests. Report resource counts, hashes, sizes and any regression.
Use the same measured oracle and simulated dispatch as the linked chain
round, and separately test expansion to ordinary native finalizations.

Additional comparisons before measurement. Combine this pass with
the separate inverse-CDF digit lookup and compare the two backends.
For the stock-compatible backend, specialize the two known internal
chain shapes directly and keep all checks on signature inputs. The
dispatched prototype must have the same four frame transcripts as
the stock-compatible implementation. Keep the general descriptor
validation experiment separate.

Check the final portable class with the newly merged default compiler
5dc08c62a in addition to the existing 953a81ec1 compiler. Recheck all
four frames, raw budgets, ABI, and class bytes. Preserve regressions.

## Result

Measured with one Rayon thread on Apple M4 Max, macOS 15.3.1, Rust 1.97.1.
Each new arm ran a stock check followed by two ABBA comparisons of all
20 tests. Validation includes setup, deployment and assertions. Gas is a
test-runner estimate. The new source changes build on top of the earlier
[portable and simulated preparations](../blakechain). The ISA extension
remains experimental. No claim is made about proving, block admission,
latency or transaction throughput.

| Build | Steps | Estimated gas | Range checks | Holes | CASM words |
|---|---:|---:|---:|---:|---:|
| Stock 5972a12ed | 462,057 | 61,744,950 | 82,814 | 16,443 | 45,074 |
| Previous portable | 285,578 | 40,179,386 | 43,509 | 9,623 | 42,006 |
| [Portable frames](ordinary_frames.json) | 264,020 | 37,316,495 | 39,950 | 8,268 | 48,877 |
| [Portable frames + WOTS](ordinary.json) | 258,087 | 36,652,455 | 39,027 | 8,059 | 53,844 |
| Previous simulated | 90,972 | 43,285,174 | 14,879 | 3,336 | 41,418 |
| [Simulated frames](frames.json) | 70,559 | 40,531,903 | 11,351 | 2,044 | 44,471 |
| [Simulated frames + WOTS](both.json) | 64,626 | 39,867,863 | 10,428 | 1,835 | 49,438 |

The portable combination uses 44.1% fewer steps and 40.6% less gas
than stock. [Merged default 5dc08c62a](merged.json) also produced the
same class bytes and all 20 counter vectors as 953a81ec1. The experimental
combination uses 7.15× fewer steps than stock but still needs 28,626 fewer
steps to reach 36k. Metering every chain at its maximum raises its estimate
above the portable build. Fixed compatibility and ABI checks cover the
ordinary classes only for stock acceptance. The simulator counts 177
dispatches, including seven empty chains, and 92 remaining single native
compressions. Its 2,170 internal transitions are simulated. The ordinary
path executes every one of the 2,262 native finalizations.

The four original account inputs kept their ordered frames. The three
alternate verification tests (excluding account deployment) used 259,484
to 261,293 portable steps or 64,716 to 65,570 simulated steps. Regressions
include 3,619 additional holes versus stock in the malformed-group test
and 375,724 extra estimated gas in the isolated simulated special-guard test.
A larger lookup table for FTS ranks raised a preliminary 73,070-step
simulated result to 78,765. Moving the span inside each branch brought
it down to 71,569. Keeping the original packed values with the span change
cost 72,167 and avoided adding 892 table elements. We chose this smaller
table before caching the path row. The separate [WOTS round](../rankfusion)
documents adverse rank cases.

## Scope and assurance

[Frame changes](frames.patch) cache immutable address words, carry a
checked node in five words between guard invocations and avoid reconstructing
a full digest on each tree step. The derived path row is invariant under
the immutable position. The last height is at most 9, guard depth at most
3, and the decoder bounds the layer and index. Authentication siblings
and Merkle nodes are below 2^128, so no high bit contributes. WOTS preserves
the high bit and sets the high depth word explicitly. The direct
[portable implementation](portable.py) specializes known internal chains.
It is not the public arbitrary-descriptor routine, which has its own
[malformed-input checks](../expandedchain). The simulated arm uses
the [checked experimental primitive](../blakechain/SPEC.md).

[Frames.lean](Frames.lean) builds on the chain proof and checks the
header split, node words, Merkle reduction, public root, layer selection
and row arithmetic. The caller-to-bound mapping is reviewed and tested,
not machine-verified. [Boundary probes](boundaries.json) add 156 cases
per backend. They cover all high-bit combinations, maximal addresses,
nonce truncation, boundary chain depths, zero-length and full chains,
the exceptional guard and both 9- and 10-row cyclic layouts. All 176 tests
passed on each expanded suite. [Raw observations](observations.json.gz)
support offline replay of the 20-case suite including dynamic opcode counts,
compression inputs and outputs. The raw observer and native hash are trusted.

## Replay

From this folder, run the offline check with Python 3.12+ and Lean 4.36.0.
Use fresh paths for a new comparison. Set O to the prepared opcode directory
from the parent round, J to Jezero and TREE to the merged default checkout.
The capture stores generated inputs, class files and raw output in W.
The boundary script expects W at O/fusion/round. The packaging command
validates file digests and class hashes against the recorded receipts.

```sh
python3 -B review.py
W="$O/fusion/round"
python3 -B capture.py "$O" "$J" "$W" "$W/receipts"
python3 -B boundaries.py "$O"
python3 -B merged.py "$W" "$TREE" "$J" "$W/default-export"
python3 -B package.py "$O" "$W" "$J" "$W/inputs.zip"
```

[Class hashes](classes.json) identify the stock and four candidate pairs.
The local ZIP includes only public fixtures. For the pinned local export
its SHA-256 is 7ae12c4d5786ea73b637a22b7ce52f94305fc26929e2dc4bc8813b7561bc85c4.
