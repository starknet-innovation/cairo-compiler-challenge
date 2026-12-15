import Std

/-! Witness-level specification of the Jezero BLAKE2s descriptor.
The unkeyed final compression on exactly 16 little-endian words is a parameter.
Memory is immutable and already typed, with one row per pair. -/
namespace BlakeChain

local notation "W" => (2^32 : Nat)
local notation "B" => (2^25 : Nat)
local notation "P" => (2^251 + 17*2^192 + 1 : Nat)

structure Node where
  a : Nat
  b : Nat
  c : Nat
  d : Nat
  hi : Nat

def Node.valid (x : Node) : Prop :=
  x.a < W ∧ x.b < W ∧ x.c < W ∧ x.d < W ∧ x.hi < 2

def Node.value (x : Node) : Nat :=
  x.a + W*x.b + 2^64*x.c + 2^96*x.d + 2^128*x.hi

def zero : Node := ⟨0, 0, 0, 0, 0⟩

structure Digest where
  a : Fin W
  b : Fin W
  c : Fin W
  d : Fin W
  e : Fin W
  f : Fin W
  g : Fin W
  h : Fin W

def Digest.value (h : Digest) : Nat :=
  h.a.val + W*h.b.val + 2^64*h.c.val + 2^96*h.d.val + 2^128*h.e.val
  + 2^160*h.f.val + 2^192*h.g.val + 2^224*h.h.val

def Digest.middle (h : Digest) : Nat := h.e.val + W*h.f.val

theorem middle_fit (h : Digest) : h.middle < 2^64 := by
  unfold Digest.middle
  omega

def reduce (h : Digest) (m : Nat) : Node :=
  let r := h.middle % m
  ⟨h.a.val, h.b.val, h.c.val, h.d.val % B + B*(r%128), r/128⟩

theorem bounded (h : Digest) (m : Nat) (hm : m = 135 ∨ m = 143) :
    (reduce h m).valid := by
  simp only [reduce, Node.valid]
  rcases hm with rfl | rfl <;> omega

-- The separate-word implementation produces the same 129-bit node as
-- chain_node / step1_node on the little-endian digest.
theorem packed (h : Digest) (m : Nat) :
    (reduce h m).value = h.value % 2^121 + 2^121*((h.value / 2^128 % 2^64) % m) := by
  have mid : h.value / 2^128 % 2^64 = h.middle := by
    unfold Digest.value Digest.middle
    omega
  rw [mid]
  simp only [reduce, Node.value, Digest.value]
  omega

structure QR where
  q : Nat
  r : Nat

def divide (x m : Nat) : QR := ⟨x/m, x%m⟩

-- Constraints bind both witnesses. The field equality is intentionally
-- weaker than integer equality until the quotient and remainder are bounded.
def QR.check (c : QR) (x m : Nat) : Prop :=
  c.q < 2^64 ∧ c.r < m ∧ (c.r + m*c.q) % P = x

theorem division (c : QR) (x m : Nat) (hx : x < 2^64) (hm : 0 < m) (small : m ≤ B) :
    c.check x m ↔ c = divide x m := by
  constructor
  · rintro ⟨hq, hr, he⟩
    have b := Nat.mul_le_mul_right c.q small
    rw [Nat.mod_eq_of_lt (by omega : c.r + m*c.q < P)] at he
    obtain ⟨q, r⟩ := (Nat.div_mod_unique hm).mpr ⟨he, hr⟩
    unfold divide
    rw [q, r]
  · rintro rfl
    simp only [QR.check, divide, Nat.mod_add_div]
    exact ⟨Nat.lt_of_le_of_lt (Nat.div_le_self x m) hx, Nat.mod_lt x hm,
      Nat.mod_eq_of_lt (by omega)⟩

structure Witness where
  residue : QR
  trunc : QR
  split : QR

def expected (h : Digest) (m : Nat) : Witness :=
  ⟨divide h.middle m, divide h.d.val B, divide (h.middle % m) 128⟩

def Witness.check (v : Witness) (h : Digest) (m : Nat) : Prop :=
  v.residue.check h.middle m ∧ v.trunc.check h.d.val B ∧ v.split.check v.residue.r 128

def Witness.output (v : Witness) (h : Digest) : Node :=
  ⟨h.a.val, h.b.val, h.c.val, v.trunc.r + B*v.split.r, v.split.q⟩

theorem binding (v : Witness) (h : Digest) (m : Nat) (hm : m = 135 ∨ m = 143) :
    v.check h m ↔ v = expected h m := by
  rcases v with ⟨r,t,s⟩
  simp only [Witness.check, division r _ m (middle_fit h) (by omega) (by omega),
    division t h.d.val B (by omega) (by decide) (by decide)]
  constructor
  · rintro ⟨rfl,rfl,hs⟩
    have lim := Nat.mod_lt h.middle (by omega : 0 < m)
    rw [division s _ _ (by simp only [divide]; omega) (by decide) (by decide)] at hs
    rw [hs]
    rfl
  · intro he
    simp only [expected, Witness.mk.injEq] at he
    rcases he with ⟨rfl,rfl,rfl⟩
    have lim := Nat.mod_lt h.middle (by omega : 0 < m)
    exact ⟨rfl, rfl, (division _ _ 128 (by simp only [divide]; omega)
      (by decide) (by decide)).mpr rfl⟩

abbrev Address := Nat × Nat
abbrev Row := Node × Node

structure Call where
  header : Nat
  depthHi : Nat
  lo : Nat
  hi : Nat
  start : Nat
  stop : Nat
  pairs : Nat
  seed : Node
  rows : List Row
  base : Address
  limit : Address
  out : Address

namespace Call

def kind (d : Call) : Nat := d.header / 256 % 16
def layer (d : Call) : Nat := d.header / 4096 % 16
def index (d : Call) : Nat := d.header / 65536 % 4096
def depth (d : Call) : Nat := d.header / 2^28 + 16*d.depthHi
def ordinary (d : Call) : Nat := 18 + d.layer%2

def shape (d : Call) : Prop :=
  (d.kind = 3 ∧ d.layer ≤ 14 ∧ d.depth ≤ 3 ∧ d.stop ≤ 19 ∧ d.pairs = 0) ∨
  (d.kind = 0 ∧ d.layer < 4 ∧ d.stop ≤ (if d.layer % 2 = 0 then 53 else 42) ∧
    d.depth < d.ordinary + 3 ∧ d.pairs = (if d.depth < d.ordinary then 0 else (d.ordinary+1)/2))

structure Valid (d : Call) : Prop where
  low : d.header < W
  byte : d.header % 256 = 0
  top : d.depthHi < 2
  addr : d.lo < W ∧ d.hi < W
  bounds : d.start ≤ d.stop ∧ d.stop ≤ 53
  input : d.seed.valid
  shapeOK : d.shape
  span : d.limit = (d.base.1, d.base.2 + 10*d.pairs)
  addresses : d.limit.2 < 2^64 ∧ d.out.2 + 4 < 2^64
  size : d.rows.length = d.pairs
  nodes : ∀ r ∈ d.rows, r.1.valid ∧ r.2.valid

def modulus (d : Call) (s : Nat) : Nat :=
  if d.kind = 3 ∧ d.layer = 14 ∧ d.depth = 2 ∧ s = 0 then 143 else 135

theorem mod_cases (d : Call) (s : Nat) : d.modulus s = 135 ∨ d.modulus s = 143 := by
  unfold modulus
  split <;> simp

def cursor (d : Call) (s : Nat) : Nat :=
  (3*(d.depth - d.ordinary) + (d.stop - 1 - s)) % d.pairs

def read (d : Call) (s : Nat) : Row :=
  if h : d.cursor s < d.rows.length then d.rows[d.cursor s] else (zero, zero)

def address (d : Call) (s : Nat) : Option Address :=
  if d.pairs = 0 then none else some (d.base.1, d.base.2 + 10*d.cursor s)

theorem pairsOK (d : Call) (v : d.Valid) : d.pairs = 0 ∨ d.pairs = 9 ∨ d.pairs = 10 := by
  rcases v.shapeOK with h | ⟨_,_,_,_,h⟩
  · exact Or.inl h.2.2.2.2
  · unfold ordinary at h
    split at h <;> omega

-- Jezero decrements the pair cursor with wraparound after each absorbing call.
theorem decrement (d : Call) (v : d.Valid) (s : Nat) (more : s+1 < d.stop)
    (active : d.pairs ≠ 0) :
    d.cursor (s+1) = if d.cursor s = 0 then d.pairs-1 else d.cursor s-1 := by
  unfold cursor
  rcases d.pairsOK v with h | h | h
  · contradiction
  all_goals rw [h]; split <;> omega

theorem read_checked (d : Call) (v : d.Valid) (s : Nat) :
    (d.read s).1.valid ∧ (d.read s).2.valid ∧
    ((d.pairs = 0 ∧ d.read s = (zero, zero) ∧ d.address s = none) ∨
      (d.cursor s < d.pairs ∧ d.base.2 + 10*d.cursor s + 9 < d.limit.2 ∧
       d.address s = some (d.base.1, d.base.2 + 10*d.cursor s))) := by
  by_cases empty : d.pairs = 0
  · have r : d.read s = (zero, zero) := by simp [read, v.size, empty]
    have z : zero.valid := by unfold Node.valid zero; decide +kernel
    rw [r]
    exact ⟨z, z, Or.inl ⟨empty, rfl, by simp [address, empty]⟩⟩
  · have ix : d.cursor s < d.pairs := Nat.mod_lt _ (by omega)
    have j : d.cursor s < d.rows.length := by rw [v.size]; exact ix
    have fitted := v.nodes _ (List.getElem_mem j)
    rw [read, dite_eq_left j]
    exact ⟨fitted.1, fitted.2, Or.inr ⟨ix, by rw [v.span]; simp only; omega,
      by simp [address, empty]⟩⟩

def upper (d : Call) (s : Nat) (x : Node) : Nat :=
  d.depthHi + 2*s + 256*(x.hi + 2*(d.read s).1.hi + 4*(d.read s).2.hi)

def frame (d : Call) (s : Nat) (x : Node) : List Nat :=
  let (l,r) := d.read s
  [d.header, d.upper s x, d.lo, d.hi, x.a, x.b, x.c, x.d, l.a, l.b, l.c, l.d, r.a, r.b, r.c, r.d]

theorem header_value (d : Call) (v : d.Valid) (s : Nat) (x : Node) :
    d.header + W*d.upper s x =
    256*d.kind + 4096*d.layer + 65536*d.index + 2^28*d.depth + 2^33*s +
      2^40*(x.hi + 2*(d.read s).1.hi + 4*(d.read s).2.hi) := by
  have hd := v.byte
  unfold upper kind layer index depth
  omega

theorem layout (d : Call) (v : d.Valid) (s : Nat) (step : s < d.stop) (x : Node) (ok : x.valid) :
    (d.frame s x).length = 16 ∧ ∀ word ∈ d.frame s x, word < W := by
  obtain ⟨l, r, _⟩ := d.read_checked v s
  have top := v.top
  have endOK := v.bounds
  have low := v.low
  have addr := v.addr
  unfold Node.valid at l r ok
  have up : d.upper s x < W := by unfold upper; omega
  constructor
  · rfl
  · simp only [frame, List.mem_cons, List.not_mem_nil, or_false]
    intro a choices
    omega

end Call

abbrev Final64 := List Nat → Digest

structure Step where
  counter : Nat
  row : Option Address
  frame : List Nat
  digest : Digest
  cells : Witness
  after : Node

def Step.checked (b : Step) (f : Final64) (d : Call) (s : Nat) (x : Node) : Prop :=
  b.counter = s ∧ b.row = d.address s ∧ b.frame = d.frame s x ∧
  b.digest = f b.frame ∧ b.cells.check b.digest (d.modulus s) ∧
  b.after = b.cells.output b.digest

def single (f : Final64) (d : Call) (s : Nat) (x : Node) : Node :=
  reduce (f (d.frame s x)) (d.modulus s)

def canonical (f : Final64) (d : Call) (s : Nat) (x : Node) : Step :=
  let frame := d.frame s x
  let digest := f frame
  ⟨s, d.address s, frame, digest, expected digest (d.modulus s), single f d s x⟩

theorem step_exact (b : Step) (f : Final64) (d : Call) (s : Nat) (x : Node) :
    b.checked f d s x ↔ b = canonical f d s x := by
  constructor
  · rcases b with ⟨_,_,_,_,_,_⟩
    simp only [Step.checked, binding _ _ _ (d.mod_cases s)]
    rintro ⟨rfl,rfl,rfl,rfl,rfl,rfl⟩
    rfl
  · rintro rfl
    exact ⟨rfl,rfl,rfl,rfl,(binding _ _ _ (d.mod_cases s)).mpr rfl,rfl⟩

def repeated (f : Final64) (d : Call) (s : Nat) (x : Node) : Nat → Node
  | 0 => x
  | n+1 => repeated f d (s+1) (single f d s x) n

def trace (f : Final64) (d : Call) (s : Nat) (x : Node) : Nat → List Step
  | 0 => []
  | n+1 => canonical f d s x :: trace f d (s+1) (single f d s x) n

-- The end counter is a public input, not the witness length.
def check (f : Final64) (d : Call) (s : Nat) (x : Node) (y : Node) : List Step → Prop
  | [] => s = d.stop ∧ y = x
  | b::bs => s < d.stop ∧ b.checked f d s x ∧ check f d (s+1) b.after y bs

theorem chain_exact (f : Final64) (d : Call) (s : Nat) (x y : Node)
    (bs : List Step) (n : Nat) (limits : s+n = d.stop) :
    check f d s x y bs ↔ bs = trace f d s x n ∧ y = repeated f d s x n := by
  induction n generalizing s x bs with
  | zero =>
    cases bs <;> simp [check, trace, repeated, show s = d.stop by omega]
  | succ n ih =>
    cases bs with
    | nil => simp [check, trace, show s ≠ d.stop by omega]
    | cons b rest =>
      rw [check, trace, repeated, step_exact, List.cons.injEq]
      constructor
      · rintro ⟨_, rfl, h⟩
        exact let e := (ih (s+1) (single f d s x) rest (by omega)).mp h
              ⟨⟨rfl, e.1⟩, e.2⟩
      · rintro ⟨⟨rfl, a⟩, h⟩
        exact ⟨by omega, rfl, (ih (s+1) (single f d s x) rest (by omega)).mpr ⟨a,h⟩⟩

theorem trace_layout (f : Final64) (d : Call) (v : d.Valid) (s : Nat) (x : Node)
    (ok : x.valid) (n : Nat) (limits : s+n = d.stop) :
    (trace f d s x n).length = n ∧ (repeated f d s x n).valid ∧
      ∀ b ∈ trace f d s x n, b.frame.length = 16 ∧ ∀ w ∈ b.frame, w < W := by
  induction n generalizing s x with
  | zero => simp [trace, repeated, ok]
  | succ n ih =>
    have hv : (single f d s x).valid := bounded _ _ (d.mod_cases s)
    obtain ⟨len,last,all⟩ := ih (s+1) (single f d s x) hv (by omega)
    rw [trace, repeated, List.length_cons, len]
    refine ⟨rfl, last, ?_⟩
    intro b member
    rcases List.mem_cons.mp member with rfl | tail
    · exact d.layout v s (by omega) x ok
    · exact all b tail

def accepts (f : Final64) (d : Call) (bs : List Step) (ptr : Address) (y : Node) : Prop :=
  d.Valid ∧ d.out = ptr ∧ check f d d.start d.seed y bs

theorem chain (f : Final64) (d : Call) (bs : List Step) (ptr : Address) (y : Node) :
    accepts f d bs ptr y ↔
      d.Valid ∧ d.out = ptr ∧ bs = trace f d d.start d.seed (d.stop-d.start) ∧
      y = repeated f d d.start d.seed (d.stop-d.start) := by
  unfold accepts
  by_cases v : d.Valid
  · rw [chain_exact _ _ _ _ _ _ (d.stop-d.start) (Nat.add_sub_of_le v.bounds.1)]
  · simp [v]

theorem sound (f : Final64) (d : Call) (bs : List Step) (ptr : Address) (y : Node)
    (accepted : accepts f d bs ptr y) :
    bs.length = d.stop-d.start ∧ y.valid ∧
      ∀ b ∈ bs, b.frame.length = 16 ∧ ∀ w ∈ b.frame, w < W := by
  obtain ⟨v,_,rfl,rfl⟩ := (chain f d bs ptr y).mp accepted
  exact trace_layout f d v d.start d.seed v.input _ (Nat.add_sub_of_le v.bounds.1)


-- A second specification uses whole 129-bit nodes, 64-bit headers,
-- and a descending cyclic cursor, as in the unoptimized verifier.
def limbs (x : Nat) : List Nat := [x%W, x/W%W, x/2^64%W, x/2^96%W]

theorem split_node (x : Node) (h : x.valid) :
    limbs x.value = [x.a, x.b, x.c, x.d] ∧ x.value / 2^128 = x.hi ∧ x.value < 2^129 := by
  unfold Node.valid at h
  simp only [limbs, Node.value, List.cons.injEq, and_true]
  omega

def rowAt (d : Call) (i : Nat) : Row :=
  if k : i < d.rows.length then d.rows[i] else (zero, zero)

def refBlock (d : Call) (s i x : Nat) : List Nat :=
  let l := (rowAt d i).1.value
  let r := (rowAt d i).2.value
  let mask := x / 2^128 + 2*(l / 2^128) + 4*(r / 2^128)
  let word := 256*d.kind + 4096*d.layer + 65536*d.index + 2^28*d.depth + 2^33*s + 2^40*mask
  [word%W, word/W, d.lo, d.hi] ++ limbs x ++ limbs l ++ limbs r

theorem ref_layout (d : Call) (v : d.Valid) (s : Nat) (x : Node) (ok : x.valid) :
    refBlock d s (d.cursor s) x.value = d.frame s x := by
  obtain ⟨l,r,_⟩ := d.read_checked v s
  obtain ⟨x1,x2,_⟩ := split_node _ ok
  obtain ⟨l1,l2,_⟩ := split_node _ l
  obtain ⟨r1,r2,_⟩ := split_node _ r
  have hl : rowAt d (d.cursor s) = d.read s := rfl
  simp only [refBlock, hl, x1, x2, l1, l2, r1, r2, ← d.header_value v s x]
  rw [Nat.add_mul_mod_self_left, Nat.mod_eq_of_lt v.low, Nat.add_mul_div_left _ _ (by decide),
    Nat.div_eq_of_lt v.low, Nat.zero_add]
  rfl

def refStep (f : Final64) (d : Call) (s i x : Nat) : Nat :=
  let h := (f (refBlock d s i x)).value
  h % 2^121 + 2^121*((h / 2^128 % 2^64) % d.modulus s)

def reference (f : Final64) (d : Call) (s i x : Nat) : Nat → Nat
  | 0 => x
  | n+1 =>
    reference f d (s+1) (if i=0 then d.pairs-1 else i-1) (refStep f d s i x) n

theorem refinement (f : Final64) (d : Call) (v : d.Valid) (x : Node) (ok : x.valid)
    (s i n : Nat) (limits : s+n=d.stop) (pos : 0 < n → d.pairs ≠ 0 → i=d.cursor s) :
    reference f d s i x.value n = (repeated f d s x n).value := by
  induction n generalizing s i x with
  | zero => rfl
  | succ n ih =>
    have inputs : refBlock d s i x.value = d.frame s x := by
      by_cases z : d.pairs = 0
      · have empty : d.rows = [] := List.length_eq_zero_iff.mp (v.size.trans z)
        rw [← ref_layout d v s x ok]
        simp only [refBlock, rowAt, empty, List.length_nil, Nat.not_lt_zero, ↓reduceDIte]
      · rw [pos (by omega) z, ref_layout d v s x ok]
    have next : refStep f d s i x.value = (single f d s x).value := by
      unfold refStep single
      rw [inputs, packed]
    rw [reference, repeated, next]
    apply ih _ (bounded _ _ (d.mod_cases s)) _ _ (by omega)
    intro more hasRows
    rw [pos (by omega) hasRows, d.decrement v s (by omega) hasRows]

theorem equivalent (f : Final64) (d : Call) (bs : List Step) (ptr : Address) (y : Node)
    (accepted : accepts f d bs ptr y) :
    y.value = reference f d d.start (d.cursor d.start) d.seed.value (d.stop-d.start) := by
  obtain ⟨v,_,_,rfl⟩ := (chain f d bs ptr y).mp accepted
  exact (refinement f d v d.seed v.input _ _ _ (Nat.add_sub_of_le v.bounds.1)
    (fun _ _ => rfl)).symm

#print axioms equivalent

#print axioms packed
#print axioms binding
#print axioms Call.header_value
#print axioms Call.decrement
#print axioms Call.read_checked
#print axioms chain
#print axioms sound
end BlakeChain
