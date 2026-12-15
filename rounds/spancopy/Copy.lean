import Std

namespace SpanCopy

variable {α β : Type}

-- The metered generated loop either runs out of successful withdrawals
-- or returns both the remaining cursor and owned destination. Charge one
-- successful withdrawal even on the empty test. The real amount of each
-- gas charge varies with the compiler and is deliberately not modeled.
def drain : Nat → List α → List α → Option (List α × List α)
  | 0, _, _ => none
  | _ + 1, [], dst => some ([], dst)
  | fuel + 1, item :: rest, dst => drain fuel rest (dst ++ [item])

theorem funded (src dst : List α) (fuel : Nat) (h : src.length < fuel) :
    drain fuel src dst = some ([], dst ++ src) := by
  induction src generalizing fuel dst with
  | nil => cases fuel with
    | zero => omega
    | succ n => simp [drain]
  | cons item rest ih =>
    cases fuel with
    | zero => omega
    | succ n =>
      simp only [List.length_cons] at h
      rw [drain, ih _ _ (by omega), List.append_assoc, List.singleton_append]

-- The consumer observes only the immutable snapshot. β may include the
-- execution's result/error, observable effects and continuation state.
-- Neither an owned array nor an alias permitting append escapes.
theorem bypass (src : List α) (read : List α → β) (fuel : Nat) (h : src.length < fuel) :
    (drain fuel src []).map (fun (_, owned) => read owned) = some (read src) := by
  simp [funded src [] fuel h]

-- Omitting funding or nonempty destination guards would invalidate bypass.
example : drain 2 [1,2] [] = none := by decide
example : drain 3 [1,2] [0] ≠ some ([],[1,2]) := by decide

#print axioms funded
#print axioms bypass
end SpanCopy
