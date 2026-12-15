import Std

/-! A known-AP use sequence either proceeds through all checked uses or
    terminates with a side exit that drops the remaining source. Model the
    observable state independently of private stack addresses and gas. -/
namespace Materialize

variable {σ : Type}

structure Action (σ : Type) where
  apply : Nat → σ → σ × Bool
  pushed : List Nat

-- The bool returned by a consumer selects fallthrough. The Nat counts
-- materializations in the original sequence, including the failing use.
def baseline (c : Nat) (s : σ) : List (Action σ) → σ × Nat
  | [] => (s, 0)
  | a :: rest =>
    let r := a.apply c s
    if r.2 then
      let next := baseline c r.1 rest
      (next.1, next.2 + 1)
    else (r.1, 1)

-- Known stack changes insert arbitrary new cells on top. An absent reference
-- is a fault, so successful refinement must also prove lookup is defined.
def cached (cells : List Nat) (index : Nat) (s : σ) : List (Action σ) → Option σ
  | [] => some s
  | a :: rest =>
    match cells[index]? with
    | none => none
    | some c =>
      let r := a.apply c s
      if r.2 then cached (a.pushed ++ cells) (index + a.pushed.length) r.1 rest
      else some r.1

theorem retains {cells : List Nat} {i c : Nat} (hit : cells[i]? = some c)
    (fresh : List Nat) :
    (fresh ++ cells)[i + fresh.length]? = some c := by
  rw [List.getElem?_append_right (by omega), Nat.add_sub_cancel]
  exact hit

theorem replay {cells : List Nat} {i c : Nat} (hit : cells[i]? = some c)
    (s : σ) (steps : List (Action σ)) :
    cached cells i s steps = some (baseline c s steps).1 := by
  induction steps generalizing cells i s with
  | nil => rfl
  | cons a rest ih =>
    simp only [cached, hit, baseline]
    split
    · exact ih (retains hit a.pushed) _
    · rfl

theorem share (c : Nat) (cells : List Nat) (s : σ) (a : Action σ)
    (rest : List (Action σ)) :
    cached (c :: cells) 0 s (a :: rest) = some (baseline c s (a :: rest)).1 ∧
    1 ≤ (baseline c s (a :: rest)).2 := by
  refine ⟨replay (cells := c :: cells) (i := 0) rfl s _, ?_⟩
  simp only [baseline]
  split <;> simp

-- Algebraic counterexamples to using an untrusted 64-bit premise.
-- Both inputs fit the actual u128 parameter. The second product fits u128,
-- but its low and high halves sum to 2^64, so MASK64 minus that sum fails.
example : (2:Nat)^127 < 2^128 ∧ 2^127 * 2 ≥ 2^128 := by decide
example :
    let x : Nat := 2^64 + 2^63 - 1
    x < 2^128 ∧ x * 2 < 2^128 ∧ (x * 2) % 2^64 + (x * 2) / 2^64 = 2^64 := by decide

end Materialize
