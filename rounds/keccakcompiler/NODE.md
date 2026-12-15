# Falcon-512 Keccak-f experiment

Compare **default** (metered baseline) to **shared** (same policy plus
stack-cell sharing). **stock** is the upstream control.

| Folder | Compiler |
| --- | --- |
| stock | `5972a12ede7ef3e197da187f10c5ff20ca47278b` |
| default | `5dc08c62ab1aa82dae189f4433342c710b54ce2e` |
| shared | `4833b7ac0dd52450e6fb45605f7a2cbdb86333a7` |

Run `shasum -a 256 -c SHA256SUMS` after extraction. See `classes.json`
for Sierra, BLAKE compiled and legacy Poseidon compiled hashes, selectors
and file digests. Both compiled hash formats were cross-checked in Rust
and Starknet.js. Check node support for Sierra 1.10 and the correct hash
scheme. The two BLAKE2s accounts are byte-identical between default and
shared. A single declaration per identical class suffices.

The [source fixture](https://github.com/starknet-innovation/perseverance/tree/5343a76c2c725b664b13525823ddb5e19190141b/tests/support/devnet-fixture/pq/cairo-pq-verifiers)
is experimental and unaudited. Constructor calldata consists of 29 and
the 29 public key words. Direct accounts use the first 31 signature words.
Hint accounts use all 60. Use `shake.cairo` for SHAKE-256, and `blake.cairo`
for the counter-mode BLAKE2s profile. Signatures are valid only for the
specified message. A live transaction requires signing its transaction hash.

Each full SHAKE probe saved 5,184 steps and 518,400 estimated gas relative
to default. Direct verification went from 345,029 to 339,845 steps, hinted
from 257,618 to 252,434. Builtin and hole counts were unchanged. The
measurements include test overhead. Measure node latency and throughput
separately. `evidence/` contains raw scoped VM logs, signer controls,
compiler identity and class details.
