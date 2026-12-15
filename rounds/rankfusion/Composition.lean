import Rank
import Search

namespace RankFusion

-- The selector receives an absolute table position. The exact fallback
-- instead returns a relative digit, measured back from origin.
theorem select_absolute (cdf : Nat → Nat)
    (target unit candidate answer origin : Nat)
    (ht : 0 < target)
    (index : First cdf (((target-1)/unit)*unit + 1) candidate)
    (bin : First cdf target answer)
    (mono : ∀ i j, i ≤ j → cdf i ≤ cdf j)
    (positive : 0 < answer)
    (covered : answer ≤ origin ∧ origin-answer < 64) :
    let reverse := fun k => cdf (origin-k)
    let fallback := origin - RankSearch.search reverse target
    let pos := choose cdf target candidate fallback
    pos = answer ∧ origin-pos = origin-answer ∧
      cdf pos - target < cdf answer - cdf (answer-1) := by
  let reverse := fun k => cdf (origin-k)
  have dec : ∀ i j, i ≤ j → reverse j ≤ reverse i := by
    intro i j h
    exact mono _ _ (by omega)
  have bound : RankSearch.Bin reverse target (origin-answer) := by
    unfold RankSearch.Bin reverse
    constructor
    · exact bin.2 _ (by omega)
    · rw [show origin - (origin-answer) = answer by omega]
      exact bin.1
  have fallback := (RankSearch.correct reverse target (origin-answer) dec bound covered.2).1
  have absolute : origin - RankSearch.search reverse target = answer := by
    rw [fallback]
    omega
  have selected := choose_exact cdf target unit candidate answer _ ht index bin absolute mono
  dsimp
  unfold reverse at selected
  rw [selected]
  have below := bin.2 (answer-1) (by omega)
  have above := bin.1
  omega

end RankFusion
