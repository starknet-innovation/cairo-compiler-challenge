import Std

namespace Distance

-- Continuations are arbitrary. The first wrapped result has no uses and
-- the original underflow block contains no code except the reversed match.
def original {α : Type} (left right : Int → α) (failure : α) (x y : Int) : α :=
  if y ≤ x then left (x-y)
  else if x ≤ y then right (y-x) else failure

def signed {α : Type} (left right : Int → α) (x y : Int) : α :=
  let d := x-y
  if d < 0 then right (0-d) else left d

theorem split {α : Type} (left right : Int → α) (failure : α) (x y : Int) :
    original left right failure x y = signed left right x y := by
  unfold original signed
  dsimp only
  split <;> split
  · omega
  · rfl
  · split
    · congr 1
      omega
    · omega
  · omega

theorem reps (x y m : Int) (hx : 0 ≤ x ∧ x ≤ m) (hy : 0 ≤ y ∧ y ≤ m) :
    -m ≤ x-y ∧ x-y ≤ m ∧ (x-y < 0 → 1 ≤ 0-(x-y) ∧ 0-(x-y) ≤ m) ∧
    (¬x-y < 0 → 0 ≤ x-y ∧ x-y ≤ m) := by omega

-- A valid range check fixes the sign of any difference. An incorrect
-- branch hint cannot yield a witness on the other side.
theorem check (d m p rc : Int) (size : 0 < m ∧ m < rc ∧ 2*rc < p)
    (hd : -m ≤ d ∧ d ≤ m) :
    ((d % p < rc) ↔ 0 ≤ d) ∧ (((d+rc) % p < rc) ↔ d < 0) := by
  have rest : (d+rc) % p = d+rc := Int.emod_eq_of_lt (by omega) (by omega)
  rw [rest]
  by_cases h : 0 ≤ d
  · rw [Int.emod_eq_of_lt h (show d < p by omega)]
    omega
  · have neg : d % p = d+p := by
      calc d % p = (d+p) % p := by simp
           _ = d+p := Int.emod_eq_of_lt (by omega) (by omega)
    rw [neg]
    omega

theorem threshold {α : Type} (k x : Int) (ok underflow : α) :
    (if x ≤ k then ok else underflow) = (if x < k + 1 then ok else underflow) := by
  split <;> split <;> first | rfl | omega

#print axioms split
#print axioms reps
#print axioms check
#print axioms threshold

end Distance
