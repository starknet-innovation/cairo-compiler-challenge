import Std

namespace CheckedTail

variable {σ β ε : Type}

-- σ contains the complete next argument tuple, including implicit values.
-- β includes normal returns and panics. ε records ordered effects.
abbrev Step (σ β ε : Type) := σ → List ε × (σ ⊕ β)

def seq (a b : Step σ β ε) : Step σ β ε := fun s =>
  match a s with
  | (es, .inr done) => (es, .inr done)
  | (es, .inl next) =>
    let (fs,v) := b next
    (es ++ fs,v)

theorem assoc (a b c : Step σ β ε) : seq (seq a b) c = seq a (seq b c) := by
  funext s
  unfold seq
  cases ha : a s with
  | mk es v =>
    cases v with
    | inr done => rfl
    | inl next =>
      simp only
      cases hb : b next with
      | mk fs value =>
        cases value with
        | inr done => rfl
        | inl next' => simp [List.append_assoc]

def run (step : Step σ β ε) : Nat → Step σ β ε
  | 0 => fun s => ([], .inl s)
  | n + 1 => seq step (run step n)

-- The cloned iteration reads precisely the actual tail arguments, and
-- all local values are fresh. The SSA renaming implementation is trusted.
theorem pair (body copy : Step σ β ε) (rename : ∀ s, copy s = body s)
    (n : Nat) : run (seq body copy) n = run body (2 * n) := by
  have eq := funext rename
  subst copy
  induction n with
  | zero => rfl
  | succ n ih =>
    rw [Nat.mul_succ, show 2*n + 2 = (2*n+1)+1 from rfl]
    simp only [run, ih, assoc]

-- Small copy loops can undergo this transformation a second time.
theorem quad (body copy doubled : Step σ β ε) (rename : ∀ s, copy s = body s)
    (again : ∀ s, doubled s = seq body copy s) (n : Nat) :
    run (seq (seq body copy) doubled) n = run body (4 * n) := by
  rw [pair _ _ again n, pair _ _ rename (2 * n), ← Nat.mul_assoc]

-- An odd final exit cannot accidentally run the second member, even if
-- that exit carries a preceding effect or a failed gas withdrawal.
theorem immediate (body copy : Step σ β ε) (s : σ) (events : List ε) (done : β)
    (h : body s = (events, .inr done)) :
    seq body copy s = (events, .inr done) := by
  simp [seq, h]

#print axioms pair
#print axioms quad
#print axioms immediate
end CheckedTail
