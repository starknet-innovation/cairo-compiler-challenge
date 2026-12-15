import Std

namespace Collections

variable {b : Nat} {σ ε : Type}

-- A stored payload is a genuine unsigned number. The field embedding
-- is its natural representative and the checked cast is the inverse.
def narrow (b n : Nat) : Option (Fin b) :=
  if h : n < b then some ⟨n,h⟩ else none

theorem cast (x : Fin b) : narrow b x.val = some x := by
  simp [narrow,x.isLt]

theorem bounded (d n : Nat) (pos : 0 < d) (bound : d ≤ b) :
    n % d < b :=
  Nat.lt_of_lt_of_le (Nat.mod_lt n pos) bound

-- The transition may stop normally, throw a panic, or append one
-- bounded element. An independent trace entry includes the original
-- gas-withdrawal decision and any effects before this append.
abbrev Step (σ ε : Type) (b : Nat) := σ → ε × Except ε (Option (σ × Fin b))

def emit {α : Type} (encode : Fin b → α) (step : Step σ ε b) :
    Nat → σ → List α → List ε × Except ε (List α)
  | 0, _, xs => ([], .ok xs)
  | n+1, s, xs =>
    let (e,r) := step s
    match r with
    | .error why => ([e], .error why)
    | .ok none => ([e], .ok xs)
    | .ok (some (next,x)) =>
      let (trace,out) := emit encode step n next (xs ++ [encode x])
      (e::trace,out)

def project (r : Except ε (List (Fin b))) : Except ε (List Nat) :=
  match r with
  | .error e => .error e
  | .ok xs => .ok (xs.map Fin.val)

theorem producer (step : Step σ ε b) (n : Nat) (s : σ) (xs : List (Fin b)) :
    emit Fin.val step n s (xs.map Fin.val) =
      (emit id step n s xs).map id project := by
  induction n generalizing s xs with
  | zero => rfl
  | succ n ih =>
    cases h : step s with
    | mk event outcome =>
      cases outcome with
      | error => simp [emit,h,project]
      | ok action =>
        cases action with
        | none => simp [emit,h,project]
        | some pair =>
          rcases pair with ⟨next,v⟩
          specialize ih next (xs ++ [v])
          simp only [List.map_append,List.map_cons,List.map_nil] at ih
          simp [emit,h,ih]

-- The typed reader returns the exact same lanes in their original
-- order. The tail is the same encoded span, including a short tail.
def unpack (b : Nat) : List Nat → Option (List (Fin b))
  | [] => some []
  | x::xs => do
    let v ← narrow b x
    let rest ← unpack b xs
    pure (v::rest)

theorem reader (xs : List (Fin b)) :
    unpack b (xs.map Fin.val) = some xs := by
  induction xs with
  | nil => rfl
  | cons x xs ih => simp [unpack,cast,ih]

theorem chunks (k : Nat) (xs : List (Fin b)) :
    ((xs.map Fin.val).length ≥ k ↔ xs.length ≥ k) ∧
    unpack b ((xs.map Fin.val).take k) = some (xs.take k) ∧
    (xs.map Fin.val).drop k = (xs.drop k).map Fin.val := by
  simp; rw [← List.map_take]; exact reader _

#print axioms bounded
#print axioms producer
#print axioms chunks

end Collections
