import Std

namespace RankFusion

-- The table entry is the first CDF value containing the bucket's first rank.
-- All ranks in that bucket therefore have a true answer at or after it.
def First (f : Nat → Nat) (t x : Nat) : Prop :=
  t ≤ f x ∧ ∀ i, i < x → f i < t

def choose (f : Nat → Nat) (t a fallback : Nat) : Nat :=
  if t ≤ f a then a else if t ≤ f (a+1) then a+1 else fallback

theorem choose_exact (f : Nat → Nat) (target unit candidate answer fallback : Nat)
    (ht : 0 < target)
    (index : First f (((target-1)/unit)*unit + 1) candidate)
    (exactBin : First f target answer)
    (exactFallback : fallback = answer)
    (mono : ∀ i j, i ≤ j → f i ≤ f j) :
    choose f target candidate fallback = answer := by
  have bound := Nat.div_mul_le_self (target-1) unit
  have h : candidate ≤ answer := by
    apply Classical.byContradiction; intro bad
    have first := index.2 answer (by omega)
    have yes := exactBin.1
    omega
  unfold choose
  split
  · apply Classical.byContradiction; intro bad
    have := exactBin.2 candidate (by omega)
    omega
  · have lt : candidate < answer := by
      have := mono answer candidate
      have yes := exactBin.1
      apply Classical.byContradiction; intro bad
      specialize this (by omega)
      omega
    split
    · apply Classical.byContradiction; intro bad
      have := exactBin.2 (candidate+1) (by omega)
      omega
    · exact exactFallback

theorem bucket_bound (target unit count : Nat)
    (ht : 0 < target) (hu : 0 < unit) (hc : target ≤ count * unit) :
    (target - 1) / unit < count := by
  rw [Nat.div_lt_iff_lt_mul hu]
  omega

-- At two remaining digits each feasible pair contributes exactly one rank.
theorem final_pair (width sum rank : Nat)
    (hw : 0 < width) (hs : sum ≤ 2*(width-1))
    (hr : rank < min sum (width-1) + 1 - (sum - (width-1))) :
    let last := min sum (width-1) - rank
    last < width ∧ sum-last < width ∧ (sum-last) + last = sum ∧
      sum-last = sum-(width-1) + rank := by
  dsimp
  omega

-- Selection at the split counts prefix values at most the rank.
def advance (f : Nat → Nat) (rank lo stride : Nat) : Nat :=
  if rank ≥ f (lo+stride-1) then lo+stride else lo

theorem halve (f : Nat → Nat) (rank answer : Nat)
    (bin : First f (rank+1) answer)
    (mono : ∀ i j, i ≤ j → f i ≤ f j) (lo step : Nat)
    (h : lo ≤ answer ∧ answer < lo + 2*step) :
    advance f rank lo step ≤ answer ∧ answer < advance f rank lo step + step := by
  unfold advance
  split
  · have : lo+step ≤ answer := by
      apply Classical.byContradiction; intro bad
      have smaller := mono answer (lo+step-1) (by omega)
      have := bin.1
      omega
    omega
  · have : answer < lo+step := by
      apply Classical.byContradiction; intro bad
      have := bin.2 (lo+step-1) (by omega)
      omega
    omega

theorem split_exact (f : Nat → Nat) (rank answer : Nat)
    (bin : First f (rank+1) answer)
    (mono : ∀ i j, i ≤ j → f i ≤ f j) (h : answer < 512) :
    [256,128,64,32,16,8,4,2,1].foldl (advance f rank) 0 = answer := by
  have step := halve f rank answer bin mono
  have a := step 0 256 (by omega)
  have b := step _ 128 a
  have c := step _ 64 b
  have d := step _ 32 c
  have e := step _ 16 d
  have g := step _ 8 e
  have i := step _ 4 g
  have j := step _ 2 i
  have k := step _ 1 j
  exact Nat.le_antisymm k.left (Nat.le_of_lt_succ k.right)

end RankFusion
