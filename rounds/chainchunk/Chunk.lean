import Chain

/-! The chunk uses three RangeCheck cells per divmod, each 128 bits.
The BLAKE opcode is parameterized by its fixed IV and a final count of 64. -/
namespace BlakeChain.Chunk

local notation "P" => (2^251 + 17*2^192 + 1 : Nat)
local notation "R" => (2^128 : Nat)
local notation "B" => (2^25 : Nat)

def constraints (w : QR) (x m : Nat) :=
  w.q < R ∧ w.r < R ∧ (w.r + (R - m)) % P < R ∧ (w.r + m*w.q) % P = x

theorem exact_divmod (w : QR) (x m : Nat) (hx : x < 2^64) (hm : 0 < m) (small : m ≤ B) :
    constraints w x m ↔ w = divide x m := by
  constructor
  · rintro ⟨hq,hr,hs,he⟩
    rw [Nat.mod_eq_of_lt (by omega : w.r + (R - m) < P)] at hs
    have b := Nat.mul_le_mul_right w.q small
    rw [Nat.mod_eq_of_lt (by omega : w.r + m*w.q < P)] at he
    obtain ⟨q,r⟩ := (Nat.div_mod_unique hm).mpr ⟨he, by omega⟩
    unfold divide
    rw [q,r]
  · rintro rfl
    have q := Nat.div_le_self x m
    have r := Nat.mod_lt x hm
    simp only [constraints, divide, Nat.mod_add_div]
    rw [Nat.mod_eq_of_lt (by omega : x % m + (R - m) < P)]
    exact ⟨by omega, by omega, by omega, Nat.mod_eq_of_lt (by omega)⟩

def checked (w : Witness) (h : Digest) :=
  constraints w.trunc h.d.val B ∧ constraints w.residue h.middle 135 ∧
  constraints w.split w.residue.r 128

theorem exact_witness (w : Witness) (h : Digest) :
    checked w h ↔ w = expected h 135 := by
  rcases w with ⟨r,t,s⟩
  simp only [checked, exact_divmod t h.d.val B (by omega) (by decide) (by decide),
    exact_divmod r _ 135 (middle_fit h) (by decide) (by decide)]
  constructor
  · rintro ⟨rfl,rfl,hs⟩
    rw [exact_divmod s _ _ (by simp only [divide]; omega) (by decide) (by decide)] at hs
    rw [hs]
    rfl
  · intro he
    simp only [expected, Witness.mk.injEq] at he
    rcases he with ⟨rfl,rfl,rfl⟩
    exact ⟨rfl, rfl, (exact_divmod _ _ 128 (by simp only [divide]; omega)
      (by decide) (by decide)).mpr rfl⟩

theorem typed_upper (cursor high i : Nat) (hc : cursor < 2^16) (hh : high < 2^16)
    (hi : i < 8) : cursor + 2*i + high*256 < 2^32 := by omega

def message (d : Call) (base i : Nat) (x : Node) : List Nat :=
  [d.header, (d.depthHi + 2*base) + 2*i + x.hi*256, d.lo, d.hi,
    x.a, x.b, x.c, x.d, 0, 0, 0, 0, 0, 0, 0, 0]

theorem same_frame (d : Call) (v : d.Valid) (empty : d.pairs = 0)
    (base i : Nat) (x : Node) : message d base i x = d.frame (base+i) x := by
  have rd : d.read (base+i) = (zero,zero) := by simp [Call.read, v.size, empty]
  simp [message, Call.frame, Call.upper, rd, zero]
  omega

-- Each existential is an untrusted triple of Division hints. The transition
-- counts one final compression and accepts exactly the canonical next node.
def accepts (f : Final64) (d : Call) (base i : Nat) (x y : Node) : Nat → Prop
  | 0 => y = x
  | n+1 =>
    let h := f (message d base i x)
    ∃ w : Witness, checked w h ∧ accepts f d base (i+1) (w.output h) y n

theorem equivalent (f : Final64) (d : Call) (v : d.Valid) (empty : d.pairs = 0)
    (base i n : Nat) (x y : Node)
    (regular : ∀ j, i ≤ j → j < i+n → d.modulus (base+j) = 135) :
    accepts f d base i x y n ↔ y = repeated f d (base+i) x n := by
  induction n generalizing i x with
  | zero => rfl
  | succ n ih =>
    rw [accepts, repeated, same_frame d v empty, single, regular i (by omega) (by omega)]
    simp only [exact_witness, exists_eq_left]
    exact ih (i+1) _ (by intros; apply regular <;> omega)

theorem concatenate (f : Final64) (d : Call) (s n k : Nat) (x : Node) :
    repeated f d (s+n) (repeated f d s x n) k = repeated f d s x (n+k) := by
  induction n generalizing s x with
  | zero => simp [repeated]
  | succ n ih =>
    rw [Nat.succ_add, repeated, repeated, show s + (n+1) = s+1+n by omega]
    exact ih _ _

theorem remainder_schedule (r : Nat) (small : r < 8) :
    let a := if r ≥ 4 then 4 else 0
    let b := if r - a ≥ 2 then 2 else 0
    let c := if r - a - b = 0 then 0 else 1
    a+b+c = r := by
  simp only
  split <;> split <;> split <;> omega

#print axioms exact_divmod
#print axioms exact_witness
#print axioms typed_upper
#print axioms same_frame
#print axioms equivalent
#print axioms concatenate
#print axioms remainder_schedule
end BlakeChain.Chunk
