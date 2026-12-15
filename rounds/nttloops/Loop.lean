import Std

namespace Loop

local notation "P" => (2^251 + 17 * 2^192 + 1 : Nat)
local notation "B" => (2^128 : Nat)

-- Model the three range checks and the two field equations of the
-- KnownSmallRhs path. The hint is adversarial. Neither quotient nor
-- remainder is assumed honest. The source is any u128, not just Z_q.
def constraints (x d q r : Nat) : Prop :=
  r < B ∧ (r + (B - d)) % P < B ∧ q < B ∧
  x = ((q * d) % P + r) % P

theorem exactSplit {x d q r : Nat} (hx : x < B) (hd : 1 < d) (small : d < 2^122) :
    constraints x d q r ↔ q = x / d ∧ r = x % d := by
  have pos : 0 < d := by omega
  have red : ∀ a b : Nat, a < B → b < B →
      (constraints x d a b ↔ b < d ∧ x = a * d + b) := by
    intro a b ha hb
    have prod := Nat.mul_le_mul (Nat.le_of_lt ha) (Nat.le_of_lt small)
    have h1 : b + (B - d) < P := by omega
    have h2 : a * d < P := by omega
    have h3 : a * d + b < P := by omega
    unfold constraints
    rw [Nat.mod_eq_of_lt h1, Nat.mod_eq_of_lt h2, Nat.mod_eq_of_lt h3]
    omega
  constructor
  · intro ok
    obtain ⟨hr,eq⟩ := (red q r ok.2.2.1 ok.1).mp ok
    rw [eq, Nat.mul_comm, Nat.add_comm]
    simp [Nat.add_mul_div_left _ _ pos, Nat.div_eq_of_lt hr, Nat.mod_eq_of_lt hr]
  · rintro ⟨rfl,rfl⟩
    have hr := Nat.mod_lt x pos
    apply (red _ _ (Nat.lt_of_le_of_lt (Nat.div_le_self _ _) hx) (by omega)).mpr
    exact ⟨hr, by rw [Nat.mul_comm, Nat.add_comm, Nat.mod_add_div]⟩

abbrev Word := Fin B
abbrev Split := Word → Nat × Nat

def original (d : Nat) : Split := fun x => (x.val / d, x.val % d)

-- An arbitrary step may perform multiple reductions, branch, panic,
-- produce effects (modeled in σ), return or choose any backedge.
-- The dynamic transition carries both state and divisor. The specialized
-- recursion erases the divisor argument and binds it at the entry.
variable {σ α : Type}
abbrev Body (σ α : Type) := Split → σ → Sum α (σ × Nat)
def dynamic (body : Body σ α) : Nat → Nat → σ → Option α
  | 0, _, _ => none
  | fuel + 1, d, s =>
    match body (original d) s with
    | .inl result => some result
    | .inr (s',d') => dynamic body fuel d' s'

def fixed (body : Body σ α) (op : Split) : Nat → σ → Option α
  | 0, _ => none
  | fuel + 1, s =>
    match body op s with
    | .inl result => some result
    | .inr (s',_) => fixed body op fuel s'

theorem allIterations (body : Body σ α) (d : Nat) (hd : 1 < d) (small : d < 2^122)
    (stable : ∀ s s' d', body (original d) s = .inr (s',d') → d' = d)
    (op : Split) (checked : ∀ x, constraints x.val d (op x).1 (op x).2)
    (fuel : Nat) (s : σ) :
    dynamic body fuel d s = fixed body op fuel s := by
  have eq : op = original d := by
    funext x
    exact Prod.ext ((exactSplit x.isLt hd small).mp (checked x)).1
      ((exactSplit x.isLt hd small).mp (checked x)).2
  subst op
  induction fuel generalizing s with
  | zero => rfl
  | succ fuel ih =>
    simp only [dynamic, fixed]
    cases h : body (original d) s with
    | inl => rfl
    | inr x =>
      obtain ⟨s',d'⟩ := x
      rw [stable s s' d' h]
      exact ih s'

theorem nttRange {x q r : Nat} (hx : x < B) (check : constraints x 12289 q r) :
    q ≤ 27689996494502275487295516920153650 ∧ r ≤ 12288 := by
  have eq := (exactSplit hx (by decide) (by decide)).mp check
  omega

#print axioms exactSplit
#print axioms allIterations
#print axioms nttRange
end Loop

namespace Loop

-- Program-counter and register allocation are read from the individual
-- candidate. The hint reads AP-2. After AP advances by four, the final
-- equality refers to the identical cell at AP-6.
def template (fp offset : Nat) : List String :=
  let rc := fun i => "[[fp + -" ++ toString fp ++ "] + " ++ toString (offset+i) ++ "]"
  [ "%{ (memory[ap + 0], memory[ap + 1]) = divmod(memory[ap + -2], 12289) %}\n" ++
      "[ap + 1] = " ++ rc 0 ++ ", ap++",
    "[ap + 1] = [ap + 0] + " ++ toString (2^128 - 12289 : Nat) ++ ", ap++",
    "[ap + 0] = " ++ rc 1 ++ ", ap++",
    "[ap + -3] = " ++ rc 2 ++ ", ap++",
    "[ap + -1] = [ap + -4] * 12289",
    "[ap + -6] = [ap + -1] + [ap + -3]" ]

end Loop
