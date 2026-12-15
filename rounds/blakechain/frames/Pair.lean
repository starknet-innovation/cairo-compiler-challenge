import Std
namespace PairFrame

-- Third node of a two-node span is zero. Use exactly the source masks.
theorem header (kind layer index depth step a b : Nat) :
    (kind%16)*256 + (layer%16)*4096 + (index%4096)*65536 + (depth%32)*268435456 +
    (step%128)*8589934592 + (a%2 + 2*(b%2) + 4*(0%2))*1099511627776 =
    (kind%16)*256 + (layer%16)*4096 + (index%4096)*65536 + (depth%32)*268435456 +
    (step%128)*8589934592 + (a%2 + 2*(b%2))*1099511627776 ∧
    (kind%16)*256 + (layer%16)*4096 + (index%4096)*65536 + (depth%32)*268435456 +
    (step%128)*8589934592 + (a%2 + 2*(b%2))*1099511627776 < 2^64 := by omega

theorem pack (a b c d : Nat) (ha : a < 4294967296) (hb : b < 4294967296)
    (hc : c < 4294967296) (hd : d < 4294967296) :
    a + 4294967296*(b + 4294967296*(c + 4294967296*d)) =
    a + b*4294967296 + c*18446744073709551616 + d*79228162514264337593543950336 ∧
    a + 4294967296*(b + 4294967296*(c + 4294967296*d)) < 2^128 := by omega

theorem bounded_field (n : Nat) (hn : n < 2^128) :
    n % (2^251 + 17*2^192 + 1) = n :=
  Nat.mod_eq_of_lt (by omega)

end PairFrame
