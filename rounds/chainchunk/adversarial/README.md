# Adversarial DivMod output checks

Plan before execution. Use the actual exported CASM and the compiler's
existing cairo-vm dependency. Run each complete straight-line chain
chunk from its first constant through its output box in an isolated VM
with the standard range-check validation rule. Drive initial typed inputs
from a deterministic model of the frames, checking native compression
against hashlib. Validate serialized DivMod hint sources and destinations.
Inject incorrect outputs at every static split, including field-consistent
aliases, and require rejection at the predicted instruction with the
specific expected VM error. No VM, compiler or app edits.

## What ran

[run.py](run.py) finds all four chunk bodies of lengths 1, 2, 4 and
8 in the serialized class. It checks the exact hint types, AP-relative
sources and destinations, allocation sizes, modulus and shift immediates
and expected coverage. Inputs are synthetic typed values with a maximal
16-bit initial cursor and high limb. A seed is chosen at each target
iteration so all three quotients are positive and all three remainders
can be incremented while staying in range.

[vm_cases.rs](vm_cases.rs) links against the compiled cairo-vm dependency.
It loads the actual contiguous words of each body into a fresh VM and
initializes the stack, frame pointer, IV and standard 128-bit range-check
builtin validation rule. Each test starts before the two initial constant
loads. Only the program counter origin changes. The test driver performs
the allocation and DivMod hint writes to the cells specified by the
serialized hints. The VM executes all CASM instructions, including native
BlakeFinalize, and enforces range checks and equalities. The driver
checks every frame and eight digest words against independent Python
hashlib calculations up to the fault. Honest runs continue through the
five-word output box and verify the output, AP change and all nine
range-check values per iteration.

The [chunk](chunk.json) and [packed codec](packed.json) receipts each
cover 15 honest runs and six distinct
mutations at each of 45 DivMod sites. Every forged run must fail with
the exact expected VM error and at the indicated word offset relative
to that site's hint. A crash or any other failure fails the suite.

| Replacement pair | Expected failing instruction | Error | Rejections |
|---|---:|---|---:|
| q + 1, r | +7 | DiffAssertValues | 45 |
| q, r + 1 | +7 | DiffAssertValues | 45 |
| q − 1, r + m | +4 | RangeCheckNumOutOfBounds | 45 |
| q + 1, p + r − m | +1 | RangeCheckNumOutOfBounds | 45 |
| q − inverse(m) mod p, r + 1 | +0 | RangeCheckNumOutOfBounds | 45 |
| 2¹²⁸, r | +0 | RangeCheckNumOutOfBounds | 45 |

Here p is the Cairo field prime and m is 2²⁵, 135 or 128. The middle
three range-check examples keep the field identity intact, so those
135 cases depend on enforcing the witness bounds. Separately the static
checker rejected 270 modifications of the left operand, divisor,
quotient or remainder destination, shift and multiplier in in-memory
copies of the serialized data. Those static tests are excluded from the
270 actual VM rejections per class. The two classes reuse the same
lowering, so counts are reported separately.

These are bounded tests of the emitted bodies. They assume the typed
inputs and standard builtin behavior. They do not establish whole-program
soundness, the production hint processor's behavior or a proof-system
claim. The [parent proof](../Chunk.lean) addresses the algebra.

## Reproduction

Use the parent experiment's existing compiler release dependencies and
tool fingerprint file. Only a standalone driver is linked. From this
directory point C and K at the compiler worktree and the chunk run.
Use a fresh subdirectory for each invocation.

```sh
C="$(cd ../../../workspace/chainchunk && pwd)"
K="$(cd ../../../workspace/chainrun/opcode/chunk && pwd)"
mkdir -p "$K/adversarial"
out="$(mktemp -d "$K/adversarial/check.XXXXXX")"
for arm in chunk packed; do
    python3 -B run.py "$C" "$K/capture/$arm-out/casm.json" "$out/$arm" "$K/final-tools/libs.json" >"$out/$arm.json"
    cmp "$arm.json" "$out/$arm.json"
done
```

The fourth argument is the libs.json file alongside the observer.
Receipts bind the class
bytes, cairo-vm library, sources and generated fixtures by SHA-256.
