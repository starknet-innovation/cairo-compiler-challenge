# Local account comparison

Start with stock and codec. These are the original upstream account and
the best account in this comparison that passes the standard libfunc list.
Frames is the same portable implementation before the decoder change.
Check Sierra version and class hash support on the node first.

Compare codec with packed to isolate the native chunks. Compare frames
with chunk for the same change on the previous decoder. Chunk and packed
use the existing VM opcodes with compiler ac82ce290. They require explicit
admission of blake2s_chain_chunk. The supplied allow-chunk.json changes
only this ID relative to that compiler's audited list. Use only in a
local experimental environment. The hash scheme for the compiled
classes here is BLAKE. See classes.json for both hashes and file digests.

The simulated directory contains an extension-4 class. It requires
the different dynamic-chain semantics in dynamic-spec.md, a matching
compiler feature, VM, OS, allowlist, metering and AIR. Do not execute
it on a standard node. Simulator results are provisional.

Use the public vectors.json fixtures. For account validation, use version
3, caller zero, the deployed account as transaction account, and supply
the exact reference transaction hash with its corresponding 89-felt
signature. For direct verification use the matching is_valid_signature
calldata. Replacing the message hash invalidates the signature. Test-runner
counters include setup and deployment. Measure node execution separately.
