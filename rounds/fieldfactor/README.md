# Share a field multiplier across an offset difference

Plan before measurement. The inverse transform computes both products
of a twiddle factor with opposite terms, with an offset on the positive
side. Try a general rule for adjacent, single-use felt252 expressions
w*x + c - w*y. Replace them by w*(x-y) + c. Preserve the field, every
input and the final output. Never cross calls, checks, branches or
effects, never rewrite checked integers and never match by user names.
Measure from 4833b7ac0 on the unchanged full Falcon fixture. Require a
smaller inverse, unchanged results and negative controls before adoption.
Record any adverse changes to execution, range checks, holes, gas and class
size. This experiment cannot directly change network or prover timings.

## Paused pilot

The [work in progress](https://github.com/starknet-innovation/cairo/tree/240c9e79ef285c54ac812921da619c56f3918c4f)
is isolated from the combined compiler checkpoint. [Factor.lean](Factor.lean)
passed with Lean 4.36.0. The [single smoke run](pilot.log.gz) on Apple M4 Max
with one Rayon thread passed four full verification probes on a development
build before rustfmt and removal of an unused import. SHAKE direct used
337,541 steps and BLAKE2s direct 175,378. This is exploratory evidence only.
The compiler [patch](field.patch) still needs a final build, the candidate
fixture, Clippy, the full decision and signature suites, paired stock
comparison and class hashes. No deployment or speedup claim.
