# Falcon-512 account handoff

Use **default** for the main node comparison against **stock**. All classes
and test vectors are experimental and unaudited. Check node support for
Sierra 1.10, the relevant libfunc policy and compiled class hash scheme.

| Folder | Cairo compiler | Policy |
| --- | --- | --- |
| stock | `5972a12ede7ef3e197da187f10c5ff20ca47278b` | Upstream reference |
| default | `5dc08c62ab1aa82dae189f4433342c710b54ce2e` | Retain identity-copy metering |
| on | `5dc08c62ab1aa82dae189f4433342c710b54ce2e` | Explicit unmetered identity-copy elimination |

The opt-in changes observable gas behavior near exhaustion or when gas
is inspected. Restrict it to sufficiently funded tests without gas
introspection. The default preserves the loop's metering points. Optimizing
the code can still change total gas, resource requirements and class hashes.

## Inputs and hashes

* Verify files with `shasum -a 256 -c SHA256SUMS` after extracting the archive.
* Look up the directory and variant in `classes.json`. The corresponding
  `*.contract_class.json` contains Sierra, and `*.compiled_contract_class.json`
  contains the CASM. The manifest gives the Sierra class hash, BLAKE compiled
  hash and legacy Poseidon compiled hash plus file digests and selectors.
  Starknet.js 10.8.0 computed all three hashes. Cairo's Rust implementation
  independently checked both compiled hashes. The hint files are identical
  across default and on. They need only one declaration in a shared state.
* The [pinned Perseverance verifier](https://github.com/starknet-innovation/perseverance/tree/5343a76c2c725b664b13525823ddb5e19190141b/tests/support/devnet-fixture/pq/cairo-pq-verifiers)
  supplies both fixtures and the accompanying license. `shake.cairo` uses
  SHAKE-256. `blake.cairo` uses the experimental BLAKE2s counter construction.
  Use the matching variant and public key for each.
* Constructor calldata is the public key array length 29 followed by 29
  words. The direct signature consists of the first 31 words of the fixture
  signature. The hint signature uses all 60. The fixture signature covers
  the supplied message only. Sign each actual account transaction hash
  with the matching key for the node benchmark.

## VM measurements

All rows include the indicated test harness. Account probes include deployment
and setup. These counters measure neither node latency nor proving throughput.
Gas is the Cairo test estimate. The final columns count VM range-check
builtin uses and memory holes.

| Probe | Mode | Steps | Gas | Range checks | Holes |
| --- | --- | ---: | ---: | ---: | ---: |
| BLAKE2s direct | stock | 205,778 | 23,004,380 | 25,266 | 6,169 |
| BLAKE2s direct | default | 177,682 | 19,960,510 | 22,683 | 6,526 |
| BLAKE2s direct | on | 171,892 | 19,345,600 | 22,170 | 6,526 |
| SHAKE direct | stock | 413,816 | 60,358,508 | 72,617 | 7,015 |
| SHAKE direct | default | 345,029 | 51,785,738 | 58,044 | 7,498 |
| SHAKE direct | on | 339,239 | 51,170,828 | 57,531 | 7,498 |
| BLAKE2s hint | stock | 104,985 | 12,822,710 | 18,602 | 8,644 |
| BLAKE2s hint | default and on | 90,271 | 11,187,770 | 16,311 | 8,989 |
| SHAKE hint | stock | 313,023 | 50,176,838 | 65,953 | 9,490 |
| SHAKE hint | default and on | 257,618 | 43,012,998 | 51,672 | 9,961 |
| BLAKE2s direct account | stock | 212,235 | 26,265,240 | 25,798 | 6,336 |
| BLAKE2s direct account | default | 183,992 | 23,206,700 | 23,215 | 6,696 |
| BLAKE2s direct account | on | 178,202 | 22,591,790 | 22,702 | 6,696 |
| SHAKE direct account | stock | 420,267 | 63,618,768 | 73,149 | 7,182 |
| SHAKE direct account | default | 351,333 | 55,031,328 | 58,576 | 7,668 |
| SHAKE direct account | on | 345,543 | 54,416,418 | 58,063 | 7,668 |

On an Apple M4 Max, each comparison was run stock, candidate, candidate,
stock twice. Each invocation passed all 44 tests. The logs are deduplicated
by digest in `logs/` and indexed by `matrix.json`. Extra independent SHAKE
transaction and coefficient checks for all three settings are recorded in
`signers.json`. Compiler and class export provenance is in `export.json`.

Both candidates reduce steps and increase holes on the four full verification
probes. The default saves 13,008 more steps than the modulus-only compiler
`b9d3ecdc0` on each direct verifier, including the account probe. The extra
opt-in saves a further 5,790. Neither achieves the 3× full-verification goal.
