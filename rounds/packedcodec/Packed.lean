import Std

namespace PackedCodec

-- Mask after shifting vs shifting after masking. This also proves the
-- masked input is divisible by the old power-of-two divisor.
theorem shifted_mask (x mask shift : Nat) :
    x &&& (mask * 2^shift) = (x / 2^shift &&& mask) * 2^shift := by
  rw [← Nat.shiftLeft_eq, ← Nat.shiftLeft_eq, ← Nat.shiftRight_eq_div_pow]
  apply Nat.eq_of_testBit_eq
  intro i
  rw [Nat.testBit_and, Nat.testBit_shiftLeft, Nat.testBit_shiftLeft,
      Nat.testBit_and, Nat.testBit_shiftRight]
  by_cases h : i ≥ shift
  · rw [show shift + (i-shift) = i by omega]
    simp [h]
  · simp [h]

-- The generated field constant is certified for every row against the
-- old scale. The small, unscaled masked value is used only in the proof.
theorem projected (x mask shift factor scale prime : Nat)
    (reciprocal : 2^shift * factor % prime = scale)
    (bound : (x / 2^shift &&& mask) * scale < prime) :
    (x &&& (mask * 2^shift)) * factor % prime = (x / 2^shift &&& mask) * scale := by
  rw [shifted_mask, Nat.mul_assoc, ← Nat.mul_mod_mod, reciprocal, Nat.mod_eq_of_lt bound]

-- Four batches of checks cover precisely the first 88 positions.
-- The final word at index 88 is still checked separately.
theorem coverage (i : Nat) (h : i < 88) :
    i / 22 < 4 ∧ i % 22 < 22 ∧ i / 22 * 22 + i % 22 = i := by omega

theorem disjoint (a b j k : Nat) (hj : j < 22) (hk : k < 22)
    (h : a*22+j = b*22+k) : a = b ∧ j = k := by omega

-- Bulk slices and scalar lookups access the same cells.
theorem pair (w : List Nat) (i : Nat) (h : i+1 < w.length) :
    (w.drop i).take 2 = [w[i], w[i+1]] := by
  apply List.ext_getElem
  · simp only [List.length_take, List.length_drop, List.length_cons, List.length_nil]
    omega
  · intro j hj hj'
    rw [List.getElem_take, List.getElem_drop]
    have : j = 0 ∨ j = 1 := by simp at hj'; omega
    rcases this with rfl | rfl <;> simp

theorem suffix (w : List Nat) (start slot : Nat) (length : w.length = 144)
    (h : start + slot < 144) :
    ((w.drop start).take (144 - start))[slot]'(by simp [length]; omega)
      = w[start+slot] := by
  rw [List.getElem_take, List.getElem_drop]

theorem cursor (digits : List Nat) :
    ((digits.drop 16).drop (4*31+9)).take 36 = (digits.drop 149).take 36 ∧
    16+4*31+9+36 = 185 := by
  rw [List.drop_drop]
  exact ⟨rfl, rfl⟩

def pathPrefix (atLayer : Nat → Nat) : Nat → Nat
  | 0 => 0
  | n+1 => pathPrefix atLayer n + (atLayer n - 1)

theorem unrolled (f : Nat → Nat) (layer : Nat) (h : layer ≤ 4) :
    pathPrefix f layer = if layer = 0 then 0 else
      if layer = 1 then f 0 - 1 else
      if layer = 2 then f 0 - 1 + (f 1 - 1) else
      if layer = 3 then f 0 - 1 + (f 1 - 1) + (f 2 - 1)
      else f 0 - 1 + (f 1 - 1) + (f 2 - 1) + (f 3 - 1) := by
  have choices : layer = 0 ∨ layer = 1 ∨ layer = 2 ∨ layer = 3 ∨ layer = 4 := by omega
  rcases choices with rfl | rfl | rfl | rfl | rfl <;> simp [pathPrefix]

end PackedCodec
