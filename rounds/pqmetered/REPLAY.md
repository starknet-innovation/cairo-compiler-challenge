# Reproducing the combined Falcon measurements

Run `python3 -B verify.py` from this directory for offline checks. It reads
the compressed logs, both paired sequences per policy, the original
[modulus-only](../falcon512/ntt/) and [isolated block](../nttblocks/measured/)
references, counter deltas, independent signer outcomes, source pins and
class manifests. The logs are deduplicated by SHA-256. Four stock/default
and four stock/on comparisons are represented by 16 invocations in total.

The [node handoff](HANDOFF.md) lists results, input conventions and limits.
The [class manifest](measured/classes.json) includes each ABI digest, selectors,
class hashes and file digests. The downloadable artifact in the local workspace
is `workspace/node-handoff/falcon512-metered.zip`, SHA-256
`131ddf674a539114f0949c96b1e3cd9888f404538762a31efc523f4d71c93c5f`.
Verify its contents separately after extraction with `shasum -a 256 -c SHA256SUMS`.
The offline Python review compares metadata and recorded counters. The
export procedure below recomputes the hashes from actual files.

## Re-run with built tools

Use stock `5972a12ede7ef3e197da187f10c5ff20ca47278b` and merged
`5dc08c62ab1aa82dae189f4433342c710b54ce2e` release worktrees with
`OPT_LEVEL=1`, the [spanpolicy drivers](../spanpolicy/build.py) linked to
the latter, the [Rust hash checker](../falcon512/hashes.rs), Node with the
Jezero TypeScript binding's Starknet.js 10.8.0, and the pinned
[37-file project](../falcon512/workload.py). For fresh setups follow
the [Falcon baseline](../falcon512/README.md) for the project, Rust checker
and stock account bundle. This round reused those inputs. The fresh stock
executable has its own digest and must match the archived upstream VM
counters exactly. Stock class files come from the original handoff and
must match its recorded byte digests and hashes.

With this workspace layout the following commands use an empty temporary
directory. Run the matrix independently of the other commands to retain
the comparison order. None of the scripts updates the tracked receipts.

```sh
W=$PWD/../../workspace
A=$W/chainstock
B=$W/spanpolicy
T=$W/chainrun/opcode/fusion/metered
SRC=$W/chainrun/opcode/merged/exports/falcon
O=$(mktemp -d "$W/chainrun/opcode/fusion/fullmerge/replay.XXXXXX")
P=$PWD/../../../perseverance
J=$PWD/../../../starknet-zig
python3 -B matrix.py "$A" "$B" "$T" "$SRC" "$O/measure"
python3 -B signers.py "$A" "$B" "$T" "$SRC" "$P" "$O/diff"
python3 -B accounts.py "$A" "$B" "$T" "$SRC" "$J" \
    "$W/node-handoff/falcon512-accounts.zip" "$W/nttrun/export/hashes" "$O/export"
cp "$O/export/classes.json" "$O/export/export.json" "$O/diff/signers.json" "$O/measure/"
python3 -B verify.py "$O/measure"
cmp "$O/measure/classes.json" measured/classes.json
python3 -B package.py "$O/measure" "$O/export" "$P" "$O/falcon512-metered.zip"
```

The driver checks both compiler trees before and after each measurement.
The signer differential compares direct and hinted SHAKE signatures to
an independent inverse DFT, forward evaluation and hash-to-point. Both valid
transactions must pass and both hash mutations must fail in each build.
Each build compares 3,072 coefficients across the two transactions.
These two additional transactions are separate from the 44-case benchmark.

The opt-in matches all 44 counters and four pairs of account files from
the isolated block compiler. Under the default, ten direct-path tests save
13,008 steps and 1,300,800 estimated gas each relative to modulus-only.
Every other counter and the 34 remaining tests match that reference.
Selecting the opt-in saves a further 5,790 steps, 614,910 estimated gas
and 513 range checks on each of those ten tests. See [the gas controls](guards/)
before considering that mode. All comparisons concern deterministic VM
resources and compiled classes. They do not measure wall-clock time.
