# Native-opcode SHRiNCS chunks

Experimental Sierra ID `blake2s_chain_chunk<N>` at ac82ce290. This is a
compiler-only companion to [the dynamic Perseverance operation](../blakechain/SPEC.md).
It has no extension instruction and no new hint semantics. Keep the dynamic
operation separate in the VM, OS cost table and AIR. The default Sierra
allowlist rejects both. To test a chunk class locally use the supplied
audited-list copy with only the chunk ID added, with the matching compiler.

## Types and semantics

    blake2s_chain_chunk<N>(
        rc: RangeCheck, iv: Box<[u32;8]>, header: u32, cursor: u16,
        lo: u32, hi: u32, a: u32, b: u32, c: u32, d: u32, high: u16
    ) -> (RangeCheck, Box<[u32;5]>)

N is a single integer generic argument, 1 through 8. The IV, low header
and address words are invariant and supplied once. For i from zero through
N−1, finalize one 64-byte BLAKE2s block under that IV, with these little-endian words.

    header, cursor + 2*i + 256*high, lo, hi, a, b, c, d, 0, 0, 0, 0, 0, 0, 0, 0

For digest words h0…h7, replace the node by

    r = (h4 + 2^32*h5) % 135
    a, b, c = h0, h1, h2
    d = (h3 % 2^25) + 2^25*(r % 128)
    high = r / 128

Return the final five words in that order. The operation is total on the
declared types. The input upper word fits u32 even at both u16 maxima.
The returned high word is a bit. The account supplies the unkeyed IV, a
checked node, the bound address, and cursor = depth / 16 + 2*step. No seed
is added to Jezero's wire format. This internal primitive does not validate
an arbitrary external descriptor. The caller keeps the special first
guard with modulus 143 and all pair absorption in ordinary Cairo. It skips
empty runs, uses groups of eight, then four, two and one when needed.

## CASM and metering

Straight-line expansion with N native BlakeFinalize instructions, 48N+6
total steps, AP change 27N+2, nine range checks per compression and N
Blake tokens. Inputs are materialized except for a permitted constant
offset on the RC pointer. RC advances by 9N. The result is the new pointer
at AP−1. Each message is immutable after construction. Allocation and
DivMod use the existing hints. The three divisions per step use moduli
2^25, 135 and 128 in that order. For x = q*m + r in the Cairo field,
range-check q, r and r + 2^128 − m. Bounds recover the integer equation
and force a unique quotient and remainder. The [proof](Chunk.lean)
models these exact checks and the sequence of frames. It assumes the
native finalization and immutable typed memory, and does not formalize
the Rust emitter or prove cryptographic security.

The 48N+6 model counts instructions inside the libfunc. Callers pay for
conversion, branching, iteration, box access and gas withdrawal separately.
There is no fixed 53-token charge here. For the reference validation the
four chunk sizes execute 186, 74, 75 and 60 times respectively in descending
size order. That is 1,994 native finalizations within chunks, with another
268 outside. This layout spends 31,904 instructions simply writing the
16-word message per chunk step. Achieving 36k total validation steps
requires moving work out of this instruction sequence.
