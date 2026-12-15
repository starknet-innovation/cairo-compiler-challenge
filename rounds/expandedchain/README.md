# Stock-Sierra implementation of the checked descriptor

Plan before execution. Start at the paired source pinned in
[the chain round](../blakechain/frames/paired.json). Replace the
experimental extern with a checked Cairo implementation of the exact
[descriptor](../blakechain/SPEC.md). Use the integrated compiler and its
stock-compatible opcode observer. Require 2,262 ordered native final
compressions matching the captured RV64 messages and all digest outputs
in each accepted case. Check typed malformed descriptors separately,
including invalid rows never reached by the step loop. Expect the explicit
checks to cost extra steps against the direct portable loops. Compare
with the archived stock arm, report all counters and hashes, and keep
simulation separate from executed opcodes.

## Findings

The [portable implementation](expanded.cairo) accepts the same typed
12-word descriptor and snapshot of ten-word pairs and returns the
same five-word box. Cairo panics reject malformed descriptors. Safe
array access and the established Sierra types enforce row extent,
word width and pointer layout. Raw invalid VM pointers cannot be
built through this typed source API. The implementation explicitly
checks every high bit, including unvisited rows and empty chains.

All 20 original tests passed in each run. All four accepted traces
matched the stock account byte for byte on the ordered HASH inputs and
digest outputs. Each executed 2,262 native finalizations. Of those,
2,170 belong to chains and 92 lie outside. The [separate controls](controls.json)
passed 13 exact output checks including empty chains, maximal lengths
and the special guard. They also rejected 22 negative cases with their
expected panic reasons.

[Default validation](result.json), Apple M4 Max, one Rayon thread,
including test setup, constructor, validation and result assertion.
The checked source and direct portable arms ran A/B/B/A twice.
Stock is the [prior upstream measurement](../blakechain/audit.json).
The two portable arms use compiler 953a81ec1.

| Implementation | Steps | Estimated gas | Range checks | Holes |
|---|---:|---:|---:|---:|
| Stock compiler and account | 462,057 | 61,744,950 | 82,814 | 16,443 |
| Direct portable loops | 285,578 | 40,179,386 | 43,509 | 9,623 |
| Checked descriptor in Cairo | 313,823 | 43,404,146 | 48,466 | 15,024 |

The descriptor and checks cost 28,245 more steps than direct loops.
The checked class contains 36,409 Sierra words and 43,898 CASM words.
Three controls have more holes than stock, covering the malformed codec,
special guard and WOTS rank. The review prints all increases, including
those over direct portable. Class hashes are available under
`results.classes` in each receipt.

* Sierra `0x7db6f935091615ed78679d61f66fa77d31ba71486c4a0268beea3bdabbe3751`
* Compiled `0x4cd45c82c5f41248f763b0e4503c897498424af6c49020a9632ba05326c67dd`

The [Lean model](../blakechain/assurance/Chain.lean) covers the checked
step relation, reduction, cyclic pair cursor and equivalence to repeated
single compressions. This experiment checks Cairo against that model
on selected cases. It does not prove equivalence of the compiler, VM,
or assembled Cairo implementation. It provides a reference for backend
implementers and misses the validation step target.

## Reproduce

From this directory run the offline review, or use the paired source
and immutable observers from the [opcode audit](../blakechain) with
the pinned Jezero checkout. Fresh captures require new output paths.

```sh
python3 -B review.py
export RAYON_NUM_THREADS=1
python3 -B run.py "$J" "$O" /tmp/expanded-result.json
python3 -B controls.py "$O" /tmp/expanded-controls.json
```
