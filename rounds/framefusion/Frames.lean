import Chain

namespace BlakeChain.Fusion

local notation "W" => (2^32 : Nat)

-- A low word for guard, authentication and WOTS frames. In the WOTS
-- case chain / 16 stays in the following word.
def low (kind layer index depth : Nat) :=
  4096 * layer + 256 * kind + 65536 * index + 2^28 * (depth % 16)

theorem header (kind layer index depth nonce mask : Nat)
    (hk : kind < 16) (hl : layer < 16) (hi : index < 4096)
    (hd : depth < 32) (hm : mask < 8) :
    let full := (kind % 16)*256 + (layer % 16)*4096 + (index % 4096)*65536
        + (depth % 32)*2^28 + (nonce % 128)*2^33 + mask*2^40
    full % W = low kind layer index depth ∧
    full / W = depth / 16 + 2*(nonce%128) + 256*mask ∧
    full < 2^64 := by
  unfold low
  omega

-- Mask and state words are exactly those that would have been obtained
-- by packing a 129-bit chain result then splitting it for the next block.
theorem pair (x y : Node) (a : x.valid) (b : y.valid) :
    limbs x.value ++ limbs y.value ++ limbs 0 =
      [x.a,x.b,x.c,x.d,y.a,y.b,y.c,y.d,0,0,0,0] ∧
    (x.value/2^128)%2 + 2*((y.value/2^128)%2) = x.hi + 2*y.hi ∧
    x.hi + 2*y.hi < 4 := by
  obtain ⟨lx,hx,_⟩ := split_node x a
  obtain ⟨ly,hy,_⟩ := split_node y b
  rw [lx,ly,hx,hy]
  unfold Node.valid at a b
  exact ⟨by rfl,by omega,by omega⟩

-- Guard edges and absorbed children with zero iterations must remain valid.
theorem guard_high (h : Digest) :
    (reduce h 135).valid ∧ (reduce h 143).valid :=
  ⟨bounded h _ (.inl rfl), bounded h _ (.inr rfl)⟩

def branch (h : Digest) : Nat :=
  h.a.val + W * (h.b.val + W * (h.c.val + W *
    (h.d.val % 2^24 + 2^24 * (h.middle % 135))))

theorem merkle (h : Digest) :
    branch h = h.value % 2^120 + 2^120*((h.value / 2^128 % 2^64) % 135) ∧
    branch h < 135 * 2^120 ∧ branch h / 2^128 = 0 := by
  have mid : h.value / 2^128 % 2^64 = h.middle := by
    unfold Digest.value Digest.middle
    omega
  rw [mid]
  have bound := Nat.mod_lt h.middle (show 0 < 135 by decide)
  unfold branch Digest.value
  omega

theorem public_root (h : Digest) :
    h.a.val + W*(h.b.val + W*(h.c.val + W*h.d.val)) = h.value % 2^128 := by
  unfold Digest.value
  omega

theorem top_sibling (base child : Nat) (bound : base < 135*2^120) :
    (base + child%2^19)/2^128 = 0 := by omega

theorem layer_case (layer : Nat) :
    (layer*4096 = 57344 ↔ layer = 14) ∧
    (if (if layer%2=0 then 53 else 42) = 53 then 18 else 19) = 18 + layer%2 := by
  split <;> split <;> omega

-- Row extraction depends only on the two shallow bits, fixed by position.
theorem cache_row (x y slot : Nat) (a : x ≤ 1) (b : y ≤ 1) (c : slot < 36) :
    let offset := (2*x+y)*36
    offset + slot = (2*x+y)*36 + slot ∧ offset + slot < 144 := by omega

#print axioms header
#print axioms pair
#print axioms guard_high
#print axioms merkle
#print axioms public_root
#print axioms top_sibling
#print axioms layer_case
#print axioms cache_row
end BlakeChain.Fusion
