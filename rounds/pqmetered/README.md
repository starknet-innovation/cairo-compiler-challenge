# Combined compiler with preserved metering as default

Merge the [metered block pass](../nttblocks) with the default-off
[span copy option](../spanpolicy). Measure the two policies on the
unchanged full Falcon fixture. Compare the default directly to upstream
and the modulus-only compiler. Keep the aggressive setting distinct
and check whether all four class pairs match the isolated block pass.
Check ECDSA, ABI, negative cases, and the two gas controls.
Use identical release settings on the M4 Max. Do not infer node or
prover timings from VM counters.

## Recommendation

Use the default at `5dc08c62a` for local node comparisons. This merges
`475f8f709` and `9d3cacdae` with source tree
`8f27e71bc30de02f032859600f7b2a9c38a4c474`. The default keeps every
identity-copy withdrawal in the loop. It does not preserve exact gas
amounts. The opt-in can remove the whole copy. The two [gas controls](guards)
demonstrate why the policies are separate.

| Direct account including deployment | Steps | Estimated gas | Range checks | Holes |
|---|---:|---:|---:|---:|
| SHAKE stock | 420,267 | 63,618,768 | 73,149 | 7,182 |
| SHAKE default | 351,333 | 55,031,328 | 58,576 | 7,668 |
| SHAKE opt-in | 345,543 | 54,416,418 | 58,063 | 7,668 |
| BLAKE2s stock | 212,235 | 26,265,240 | 25,798 | 6,336 |
| BLAKE2s default | 183,992 | 23,206,700 | 23,215 | 6,696 |
| BLAKE2s opt-in | 178,202 | 22,591,790 | 22,702 | 6,696 |

Default direct verification takes 345,029 SHAKE or 177,682 BLAKE2s
steps. The [profile](guards/attribution.py) attributes 14,600 to the
forward transform and 109,250 to the inverse. Their shares are 35.90%
and 69.70% respectively. SHAKE hash-to-point alone uses 187,061 steps,
exceeding the threefold target even with both transforms removed.
BLAKE2s allows at most 14,760 steps for both transforms if everything
else stays fixed. The [whole-loop bounds](../nttranges) are checked
externally and contribute no speedup to these measurements.

The default and opt-in modes each passed 44 decision tests, plus signer
and coefficient comparisons. Two repeated ABBA sequences per comparison
covered 704 total executions. The separate [82-case check](guards/check.py)
preserved the ECDSA counters on both. Rust format, Clippy and 188 Rust
tests passed on the merge. See the [handoff](HANDOFF.md), [replay](REPLAY.md)
and [all class hashes](measured/classes.json). The local package SHA-256 is
131ddf674a539114f0949c96b1e3cd9888f404538762a31efc523f4d71c93c5f.
