import Std

/-! Algebraic checks of the codec transformations. All numbers here are
    natural numbers. Casting relies on the explicit strict bounds below. -/
namespace WireCodec

local notation "B" => (2^64 : Nat)
local notation "P" => (2^251 + 17*2^192 + 1 : Nat)

def reverseBytes : Nat → Nat → Nat
  | 0, _ => 0
  | n+1, x => x % 256 * 256^n + reverseBytes n (x/256)

theorem zero_top (n x : Nat) (h : x < 256^n) :
    reverseBytes (n+1) x = reverseBytes n x * 256 := by
  induction n generalizing x with
  | zero =>
    have : x = 0 := by simp at h; omega
    simp [reverseBytes, this]
  | succ n ih =>
    have lt : x/256 < 256^n := by
      apply (Nat.div_lt_iff_lt_mul (by decide : 0 < 256)).mpr
      rwa [Nat.pow_succ] at h
    rw [reverseBytes, ih _ lt]
    conv => rhs; rw [reverseBytes, Nat.add_mul, Nat.mul_assoc]
    rw [Nat.pow_succ]

theorem shift (n x : Nat) : reverseBytes (n+1) (256*x) = reverseBytes n x := by
  rw [reverseBytes, Nat.mul_div_cancel_left _ (by decide)]
  simp

theorem full_group (x : Nat) (h : x < 2^128) :
    256*x < P ∧ (256*x < 2^128 ↔ x < 2^120) ∧
    (x < 2^120 → reverseBytes 16 (256*x) = reverseBytes 16 x / 256) := by
  refine ⟨by omega, by omega, ?_⟩
  intro hx
  rw [shift 15, zero_top 15 x hx, Nat.mul_div_cancel _ (by decide)]

theorem tail_group (x : Nat) (h : x < 2^128) :
    65536*x < P ∧ (65536*x < 2^128 ↔ x < 2^112) ∧
    (x < 2^112 → reverseBytes 16 (65536*x) = reverseBytes 16 x / 65536) := by
  refine ⟨by omega, by omega, ?_⟩
  intro hx
  rw [show 65536*x = 256*(256*x) by omega, shift 15, shift 14,
    zero_top 15 x (by omega), zero_top 14 x hx]
  omega

-- Split each lane at the next 120-bit boundary. L below is the radix of
-- the partial low word and H the radix needed from the incoming lane.
theorem project (prev x L H : Nat) (lo : prev < L) (hp : H > 0)
    (width : L*H = 2^120) :
    (prev + L*x)%2^120 = prev + L*(x%H) ∧
    (prev + L*x)/2^120 = x/H ∧ prev + L*(x%H) < 2^120 := by
  have room := Nat.mul_le_mul_left L (Nat.succ_le_of_lt (Nat.mod_lt x hp))
  rw [Nat.mul_succ] at room
  have exact := congrArg (fun a => prev + L*a) (Nat.mod_add_div x H)
  change prev + L*(x%H + H*(x/H)) = prev + L*x at exact
  rw [Nat.mul_add, ← Nat.mul_assoc L H, width, ← Nat.add_assoc] at exact
  have fits : prev + L*(x%H) < 2^120 := by omega
  rw [← exact, Nat.add_mul_mod_self_left, Nat.mod_eq_of_lt fits,
      Nat.add_mul_div_left _ _ (by decide), Nat.div_eq_of_lt fits]
  simp [fits]

theorem unpack_chain (low digit bit : Nat) (lo : low < 2^120)
    (hi : digit < 143) (hb : bit < 2) :
    let v := low + 2^120*(bit + 2*(digit%128))
    v < 2^128 ∧ v % P = v ∧ digit/128 < 2 ∧
      v + 2^128*(digit/128) = low + bit*2^120 + digit*2^121 := by
  dsimp only
  rw [Nat.mod_eq_of_lt (show low + 2^120*(bit+2*(digit%128)) < P by omega)]
  omega

-- The 64-bit dividend recurrence preserves the accumulated quotient and
-- remainder, including intermediate leading zero limbs.
theorem advance (x limb d : Nat) (hd : 0 < d) (small : d < B) (w : limb < B) :
    let next := (x%d)*B + limb
    next < 2^128 ∧ next%P = next ∧ next/d < B ∧
      (x*B + limb)/d = (x/d)*B + next/d ∧
      (x*B + limb)%d = next%d := by
  dsimp only
  have h := Nat.mod_lt x hd
  have m : x*B + limb = (x%d*B+limb) + d*(x/d*B) := by
    have l := congrArg (fun v => v*B) (Nat.mod_add_div x d)
    change (x%d+d*(x/d))*B=x*B at l
    rw [Nat.add_mul, Nat.mul_assoc d] at l
    rw [← l, Nat.add_right_comm]
  have r : x%d*B+limb < 2^128 := by omega
  have u : (x%d*B+limb)/d < B := (Nat.div_lt_iff_lt_mul hd).mpr (by omega)
  rw [m,Nat.add_mul_div_left _ _ hd,Nat.add_mul_mod_self_left, Nat.add_comm (_ / d)]
  exact ⟨r,Nat.mod_eq_of_lt (by omega),u,rfl,rfl⟩

-- For a fixed input bound the highest remaining limb is below the next
-- divisor exactly when no leading quotient limb is needed.
theorem skip (x upper d n : Nat) (bound : x ≤ upper)
    (fits : upper < B^n*d) : (x/B^n) / d = 0 := by
  rw [Nat.div_div_eq_div_mul]
  exact Nat.div_eq_of_lt (by omega)

def head := 4070112301205913600
def middle := 14182689261312000000
def nine := 14893745087865234375

def schedule : Nat → Nat → Bool
  | 0,u => decide (u < 2*nine)
  | n+1,u => decide (u < B^(n+1)*nine) && schedule n (u/nine)

def radixProduct := 11*10*10*12*114*2624*194*167*194*164*32*512*143*135^168

theorem widths :
    head = 11*10*10*12*114*2624*194*167*194*164 ∧
    middle = 32*512*143*135^6 ∧ nine=135^9 ∧
    head < B ∧ middle < B ∧ nine < B ∧
    radixProduct = head*middle*nine^18 ∧
    2^1272-1 < B^19*head ∧
    (2^1272-1)/head < B^18*middle ∧
    schedule 17 ((2^1272-1)/head/middle) = true := by decide +kernel

theorem canonical (x : Nat) :
    (x/head/middle/nine^17 < nine ↔ x < radixProduct) := by
  rw [Nat.div_div_eq_div_mul, Nat.div_div_eq_div_mul,
    Nat.div_lt_iff_lt_mul (by decide : 0 < head*(middle*nine^17))]
  rfl

theorem digits (n radix suffix : Nat) :
    n % (radix*suffix) % radix = n%radix ∧
    n % (radix*suffix) / radix = n/radix % suffix ∧
    n / (radix*suffix) = n/radix/suffix := by
  exact ⟨Nat.mod_mod_of_dvd _ (show radix ∣ radix*suffix from ⟨suffix,rfl⟩),
    Nat.mod_mul_right_div_self _ _ _, (Nat.div_div_eq_div_mul _ _ _).symm⟩

theorem assemble (x y m n : Nat) (h : x < 2^m) (k : y < 2^n) :
    2^m*y+x = 2^m*y ||| x ∧ 2^m*y+x < 2^(m+n) := by
  have r := Nat.mul_le_mul_left (2^m) (Nat.succ_le_of_lt k)
  rw [Nat.mul_succ] at r
  rw [Nat.pow_add]
  exact ⟨Nat.two_pow_add_eq_or_of_lt h y,by omega⟩

-- Split the two-lane sibling into matched bits, two adjacent chunks and
-- a transmitted high digit. A zero-width second chunk has mask zero.
theorem sibling (node x y hi m a b : Nat)
    (width : m+(a+b)=120) (small : hi < 135) :
    let l := x &&& (2^a-1)
    let r := y &&& (2^b-1)
    let t := node &&& (2^m-1)
    let low := (hi*2^120 ||| ((l ||| r*2^a)*2^m)) ||| t
    let new := hi*2^120 + l*2^m + r*2^(m+a) + t
    low = new ∧ new < 2^128 ∧ new % P = new := by
  simp only [Nat.and_two_pow_sub_one_eq_mod]
  have h := Nat.mod_lt node (Nat.pow_pos (by decide : 0<2) (n:=m))
  have k := Nat.mod_lt x (Nat.pow_pos (by decide : 0<2) (n:=a))
  have j := Nat.mod_lt y (Nat.pow_pos (by decide : 0<2) (n:=b))
  obtain ⟨e,f⟩ := assemble _ _ _ _ k j
  obtain ⟨g,r⟩ := assemble _ _ _ _ h f
  rw [width] at r
  have t := Nat.two_pow_add_eq_or_of_lt r hi
  rw [Nat.mul_comm (y%2^b), Nat.or_comm (x%2^a), ← e,
    Nat.mul_comm (2^a*(y%2^b)+x%2^a), Nat.or_assoc, ← g, Nat.mul_comm hi, ← t]
  rw [Nat.pow_add 2 m a, Nat.mul_add, ← Nat.mul_assoc, Nat.mul_comm (x%2^a),
    Nat.mul_comm (y%2^b)] at *
  have bound : 2^120 * hi + (2^m * 2^a * (y%2^b) + 2^m*(x%2^a) + node%2^m) < 2^128 := by omega
  refine ⟨by omega,by omega,Nat.mod_eq_of_lt (by omega)⟩

#print axioms full_group
#print axioms tail_group
#print axioms project
#print axioms unpack_chain
#print axioms advance
#print axioms skip
#print axioms widths
#print axioms canonical
#print axioms digits
#print axioms sibling
end WireCodec
