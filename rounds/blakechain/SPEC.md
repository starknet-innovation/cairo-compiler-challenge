# Proposed Perseverance interface for SHRiNCS BLAKE2s chains

Draft 1. Experimental target only. This is the Jezero golf variant, not a
generic keyed WOTS function. It has no public seed word. Every step starts
from the same unkeyed BLAKE2s-256 IV (word zero XOR 0x01010020). Reusing
the previous digest as the next IV would verify a different scheme.

## Sierra

`blake2s_chain(Box<[u32; 12]>, @Array<[u32; 10]>) -> Box<[u32; 5]>`.
Both inputs must be materialized. A snapshot is two pointers, start and
end, in that order. Result is one new temporary pointer, AP change +1.
The input words in order are

    header_low, depth_hi, address_lo, address_hi, start, end, pairs,
    a, b, c, d, high

All words must be u32. Require high <= 1, depth_hi <= 1,
0 <= start <= end <= 53 and header_low & 255 = 0.
Read kind = (header_low >> 8) & 15, layer = (header_low >> 12) & 15,
index = (header_low >> 16) & 4095 and depth = (header_low >> 28) + 16*depth_hi.
The caller binds these words to the verified address. The primitive
checks a frame, not membership of a particular key or leaf.

For kind 3 (guard), require layer <= 14, depth <= 3, end <= 19, pairs = 0.
For kind 0 (WOTS), require layer < 4. Even layers have ordinary = 18,
limit = 53, odd layers ordinary = 19, limit = 42. Require end <= limit
and depth < ordinary + 3. For depth < ordinary require pairs = 0,
otherwise require pairs = ceil(ordinary/2). Reject any other kind.
Enforce pairs_end = pairs_start + 10*pairs in the same segment.
Each pair is left then right, each node in a,b,c,d,high order with
the same bounds. Empty chains return the unchanged five words.

## Step relation

For s in [start, end), let L and R be zero nodes for pairs = 0.
Otherwise read the row at (3*(depth-ordinary) + end-1-s) % pairs.
Build exactly sixteen little-endian u32 words

    header_low, depth_hi + 2*s + 256*(high + 2*L.high + 4*R.high),
    address_lo, address_hi, a, b, c, d, L.a, L.b, L.c, L.d, R.a, R.b, R.c, R.d

Run one native BLAKE2s final compression, count 64 and final flag set.
For digest words h0..h7, set m = 143 only for kind 3, layer 14,
depth 2 and s = 0. Otherwise m = 135. The next state is

    r = (h4 + 2^32*h5) % m
    [h0, h1, h2, (h3 % 2^25) + 2^25*(r % 128), r / 128]

All divisions are Euclidean. Bind every remainder and quotient to its
range and the integer identity without field wrap. Constrain the initial
state, successive states, step counter, pair reads, final state, output
address and exact termination. No hint may determine an unchecked word.

## CASM and metering

The expanded semantics require exactly end-start existing BlakeFinalize
operations with the above framing and reduction between calls. The current
opcode alone does not check that glue. For a native batched backend propose
one dispatch with n checked BlakeFinalize transitions. Reserve extension
4 (4 << 63) provisionally on Perseverance only. Use existing Blake register
and flag encoding with off0 = descriptor pointer cell, off1 = pairs_start
cell, off2 = pairs_end cell, op1 AP/FP direct, NOP, regular PC/FP, AP+1.
An AllocConstantSize(5) hint supplies the output pointer in [ap]. Constrain
the five pointed-to words. Reject bad flags, malformed memory, invalid
bounds and inconsistent output. No new instruction is valid on stock.
Do not reuse a stock class hash for this encoding.

Charge bounded work before execution, including pointer access and
output. Static Sierra accounting must cover 53 compressions per call
unless the runtime enforces a sound refund. The new opcode assignment,
OS gas constants, allowlist, VM and AIR require agreement with Perseverance.
Distinguish dispatch count, actual compression count and total VM steps.
