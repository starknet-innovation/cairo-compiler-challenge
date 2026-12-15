import Std

/-! Whole butterfly-region ranges. The execution relation forgets the exact index:
    an arbitrary pair from the preceding stage overapproximates any permutation,
    chunked access or temporary buffer that contains only those words. -/
namespace Bounds

def P : Nat := 2^251 + 17*2^192 + 1

theorem canonicalProduct {x y : Nat} (hx : x < 12289) (hy : y < 12289) :
    x * y < 151019521 := by
  have ha := Nat.mul_le_mul (show x ≤ 12288 by omega) (show y ≤ 12288 by omega)
  omega

def seed (inv : Bool) := if inv then 151019521 else 12289

def scale (inv : Bool) := if inv then 24578 else 12290

def bound (inv : Bool) : List Bool → Nat
  | [] => seed inv
  | r :: s => (if r then 12289 else bound inv s) * scale inv

def ok (inv : Bool) : List Bool → Prop
  | [] => True
  | r :: s => ok inv s ∧ bound inv (r :: s) ≤ 2^126

def cut (r : Bool) (x : Nat) := if r then x % 12289 else x

def butterfly (inv odd : Bool) (a b w B : Nat) : Nat :=
  if inv then
    if odd then w * a + B * 12289 - w * b else 6145 * (a+b)
  else if odd then a + B * 12289 - w*b else a + w*b

theorem butterflyBound (inv odd : Bool) {a b w B : Nat}
    (ha : a < B) (hb : b < B) (hw : w < 12289) :
    butterfly inv odd a b w B < B * scale inv ∧
    w * b ≤ B * 12289 ∧
    (if inv then w * a else a) + B * 12289 < B * scale inv := by
  have hu := Nat.mul_le_mul_right a (Nat.le_of_lt hw)
  have hv := Nat.mul_le_mul_right b (Nat.le_of_lt hw)
  cases inv <;> cases odd <;> simp [butterfly, scale] <;> omega

theorem offsetPreservesResidue {z t B : Nat} (ht : t ≤ B * 12289) :
    ((z + B * 12289 - t : Nat) : Int) % 12289 =
    ((z : Int) - t) % 12289 := by
  rw [Int.ofNat_sub (by omega)]
  rw [Int.natCast_add, Int.natCast_mul]
  omega

inductive Lane (inv : Bool) : List Bool → Nat → Prop
  | initial {x} : x < seed inv → Lane inv [] x
  | next {a b w s} (r odd : Bool) : Lane inv s a → Lane inv s b → w < 12289 →
      Lane inv (r :: s) (butterfly inv odd (cut r a) (cut r b) w
        (if r then 12289 else bound inv s))

private theorem cutBound {x B : Nat} (r : Bool) (h : x < B) :
    cut r x < (if r then 12289 else B) := by
  cases r
  · exact h
  · exact Nat.mod_lt _ (by decide)

theorem wholeLoop {inv : Bool} {s : List Bool} {x : Nat} (h : Lane inv s x)
    (valid : ok inv s) : x < bound inv s := by
  induction h with
  | initial hx => exact hx
  | next r odd _ _ hw ia ib =>
    rw [ok] at valid
    exact (butterflyBound _ _ (cutBound r (ia valid.1)) (cutBound r (ib valid.1)) hw).1

theorem noWrap {inv : Bool} {s : List Bool} {x : Nat} (h : Lane inv s x)
    (valid : ok inv s) : x % P = x ∧ x < 2^126 := by
  have hx := wholeLoop h valid
  have hb : bound inv s ≤ 2^126 := by
    cases s with
    | nil => cases inv <;> decide
    | cons _ _ => rw [ok] at valid; exact valid.2
  have hp : 2^126 < P := by decide
  exact ⟨Nat.mod_eq_of_lt (by omega), by omega⟩

-- Lists are stored newest-first. A true bit reduces the input to this level.
def six := List.replicate 6 false
def nine := false :: false :: true :: six
def eight := List.replicate 8 false

theorem interior {x : Nat} (h : Lane true six x) :
    x < 33289887521469642241331616515358784 ∧ x / 12289 < 2^102 := by
  have hu : x < 33289887521469642241331616515358784 := wholeLoop h
    (by simp [six, List.replicate, ok, bound, seed, scale])
  omega

theorem finalSplit {x : Nat} (h : Lane true nine x) :
    x < 182455165784555528 ∧ x / 12289 < 2^44 := by
  have hu : x < 182455165784555528 := wholeLoop h
    (by simp [nine, six, List.replicate, ok, bound, seed, scale])
  omega

theorem genericMerge {x y : Nat} (h : Lane false eight x)
    (k : Lane false (true :: eight) y) :
    x < 6396340979899196849077144732900000000 ∧ y < 151031810 := by
  exact ⟨wholeLoop h (by simp [eight, List.replicate, ok, bound, seed, scale]),
         wholeLoop k (by simp [eight, List.replicate, ok, bound, seed, scale])⟩


-- The unrolled graph has no B*q offset. Use signed representatives, keeping
-- the Cairo word equal to their field residue until the final shift.
def shift : Int := 2305326338167692580222332728864932068

abbrev Path := List (Bool × Int)

def extent : Path → Int × Int
  | [] => (0, 12288)
  | (odd, w) :: s =>
    let (lo, hi) := extent s
    if odd then (lo - w * hi, hi - w * lo) else (lo + w * lo, hi + w * hi)

inductive Fast : Path → Int → Int → Prop
  | initial {a : Int} : 0 ≤ a → a < 12289 → Fast [] a a
  | next {s a b x y} (odd : Bool) (w : Int) : Fast s a x → Fast s b y → 0 ≤ w →
    Fast ((odd, w) :: s) (if odd then a - w * b else a + w * b)
      ((if odd then x - (w * y) % P else x + (w * y) % P) % P)

theorem signedBounds {s a x} (h : Fast s a x) :
    (extent s).1 ≤ a ∧ a ≤ (extent s).2 ∧ x = a % P := by
  induction h with
  | initial ha hu =>
    have hp : (12289 : Int) < P := by decide
    exact ⟨ha, by simp [extent]; omega, (Int.emod_eq_of_lt ha (by omega)).symm⟩
  | @next s a b x y odd w _ _ hw ia ib =>
    have hl := Int.mul_le_mul_of_nonneg_left ib.1 hw
    have hu := Int.mul_le_mul_of_nonneg_left ib.2.1 hw
    have hm : (w * y) % P = (w * b) % P := by
      rw [Int.mul_emod w y, ib.2.2, Int.emod_emod, ← Int.mul_emod]
    rw [ia.2.2, hm]
    cases odd
    · simp only [extent, Bool.false_eq_true, ↓reduceIte]
      exact ⟨by omega, by omega, (Int.add_emod _ _ _).symm⟩
    · simp only [extent, ↓reduceIte]
      exact ⟨by omega, by omega, (Int.sub_emod _ _ _).symm⟩

def fits (s : Path) : Bool :=
  decide (228 ≤ (extent s).1 + shift ∧
    (extent s).2 + shift ≤ 4610229656480558268426730215781171428)

theorem shifted {s a x} (h : Fast s a x) (hs : fits s = true) :
    (x + shift) % P = a + shift ∧ 0 ≤ a + shift ∧ a + shift < 2^122 ∧
    ((x + shift) % P) % 12289 = a % 12289 := by
  have ha := signedBounds h
  simp only [fits, decide_eq_true_eq] at hs
  have hp : (2: Int)^122 < P := by decide
  have hs' : 0 ≤ shift ∧ shift < P := by decide
  have hm : (x + shift) % P = a + shift := by
    rw [ha.2.2, Int.add_emod, Int.emod_emod,
        ← Int.add_emod, Int.emod_eq_of_lt (by omega) (by omega)]
  rw [hm]
  have hh : shift % 12289 = 0 := by decide
  omega

-- The arithmetic identity and residue range alone cannot bind a witness.
-- Even x=0 admits an alternative (q', r') over the Cairo field without a
-- quotient range check. Retain the three small-divisor range checks.
example : P / 12289 ≥ 2^128 ∧ P % 12289 < 12289 ∧
    ((P / 12289) * 12289 + (P % 12289)) % P = 0 := by decide


theorem decode {x digits : Nat} (h : x < 12289^(digits+1)) :
    x % 12289 < 12289 ∧ x / 12289 < 12289^digits := by
  rw [Nat.pow_succ] at h
  exact ⟨Nat.mod_lt _ (by decide), (Nat.div_lt_iff_lt_mul (by decide)).2 h⟩

-- More precise than the scalar loop invariant: transfer the lower and upper
-- endpoints for each index separately, retaining the original offset B*q.
abbrev Interval := Nat × Nat

def split (odd : Bool) (w B : Nat) (a b : Interval) : Interval :=
  if odd then
    (w * a.1 + B * 12289 - w * b.2, w * a.2 + B * 12289 - w * b.1)
  else (6145 * (a.1 + b.1), 6145 * (a.2 + b.2))

def contains (i : Interval) (x : Nat) := i.1 ≤ x ∧ x ≤ i.2

theorem tightTransfer {a b : Interval} {x y w B : Nat} (odd : Bool)
    (hx : contains a x) (hy : contains b y) :
    contains (split odd w B a b) (butterfly true odd x y w B) := by
  have ha := Nat.mul_le_mul_left w hx.1
  have hb := Nat.mul_le_mul_left w hy.1
  have hc := Nat.mul_le_mul_left w hx.2
  have hd := Nat.mul_le_mul_left w hy.2
  unfold contains at *
  cases odd <;> simp [split, butterfly] <;> omega

def checkSplit (w B : Nat) (a b even odd : Interval) : Bool :=
  decide (w < 12289 ∧ a.2 < B ∧ b.2 < B ∧ B * 24578 ≤ 2^126 ∧
    split false w B a b = even ∧ split true w B a b = odd)

theorem checkedStep {w B x y : Nat} {a b even odd : Interval}
    (ok : checkSplit w B a b even odd = true)
    (hx : contains a x) (hy : contains b y) :
    contains even (butterfly true false x y w B) ∧
    contains odd (butterfly true true x y w B) ∧
    w * x + B * 12289 < P ∧ w * y ≤ B * 12289 := by
  simp only [checkSplit, decide_eq_true_eq] at ok
  obtain ⟨hw, ha, hb, hc, rfl, rfl⟩ := ok
  have hp : 2^126 < P := by decide
  have h := butterflyBound true true (Nat.lt_of_le_of_lt hx.2 ha) (Nat.lt_of_le_of_lt hy.2 hb) hw
  exact ⟨tightTransfer false hx hy, tightTransfer true hx hy,
         Nat.lt_trans (Nat.lt_of_lt_of_le h.2.2 hc) hp, h.2.1⟩

end Bounds
