import Std

namespace RankSearch

-- The padded row is indexed backwards from row+sum.
def probe (value : Nat → Nat) (target base jump : Nat) : Nat :=
  if target ≤ value (base + jump) then base + jump else base

-- For the selected digit k, the remaining rank lies in the corresponding
-- bin. Prefix sums are nondecreasing in the tail, hence decreasing here.
def Bin (value : Nat → Nat) (target k : Nat) : Prop :=
  value (k+1) < target ∧ target ≤ value k

theorem halve (value : Nat → Nat) (t k : Nat)
    (mono : ∀ i j, i ≤ j → value j ≤ value i) (bin : Bin value t k)
    (base jump : Nat) (h : base ≤ k ∧ k < base + 2*jump) :
    probe value t base jump ≤ k ∧ k < probe value t base jump + jump := by
  unfold probe
  obtain ⟨no,yes⟩ := bin
  split
  · have : base+jump ≤ k := by
      apply Classical.byContradiction
      intro bad
      have := mono (k+1) (base+jump) (by omega)
      omega
    omega
  · have : k < base+jump := by
      apply Classical.byContradiction
      intro bad
      have := mono (base+jump) k (by omega)
      omega
    omega

def search (v : Nat → Nat) (t : Nat) : Nat :=
  let a := probe v t 0 32
  let b := probe v t a 16
  let c := probe v t b 8
  let d := probe v t c 4
  let e := probe v t d 2
  probe v t e 1

theorem correct (v : Nat → Nat) (t k : Nat)
    (mono : ∀ i j, i ≤ j → v j ≤ v i) (bin : Bin v t k) (hk : k < 64) :
    search v t = k ∧ v (search v t) - t < v k - v (k+1) := by
  have step := halve v t k mono bin
  have a := step 0 32 (by omega)
  have b := step _ 16 a
  have c := step _ 8 b
  have d := step _ 4 c
  have e := step _ 2 d
  have f := step _ 1 e
  have eq : search v t = k := by
    unfold search
    exact Nat.le_antisymm f.left (Nat.le_of_lt_succ f.right)
  rw [eq]
  unfold Bin at bin
  omega

-- Left padding prevents subtraction underflow even on infeasible probes.
-- Right padding fits the excess sum of at most one more digit.
theorem index (start sum maxTail width step : Nat) (hs : 63 ≤ start)
    (h : sum ≤ maxTail + width - 1) (hw : 1 ≤ width) (hp : step ≤ 63) :
    start + sum - step ≥ start - 63 ∧
    start + sum - step < start + maxTail + width ∧
    start + sum - step + step = start + sum := by omega

end RankSearch
