import Std

namespace FieldFactor

def original (p w x c y : Int) := ((((w*x)%p + c)%p - (w*y)%p)%p)
def factored (p w x c y : Int) := (((((x-y)%p)*w)%p + c)%p)

theorem equivalent (p w x c y : Int) :
    original p w x c y = factored p w x c y := by
  have lhs : original p w x c y = (w*x + c - w*y)%p := by
    unfold original
    rw [Int.sub_emod (w*x+c) (w*y),Int.add_emod (w*x) c]
    rw [Int.add_emod ((w*x)%p) c, Int.emod_emod]
  have rhs : factored p w x c y = ((x-y)*w+c)%p := by
    unfold factored
    rw [Int.add_emod ((x-y)*w) c, Int.mul_emod (x-y) w,
        Int.add_emod ((((x-y)%p)*w)%p) c,Int.emod_emod,
        Int.mul_emod ((x-y)%p) w,Int.emod_emod]
  rw [lhs, rhs, Int.mul_comm (x-y), Int.mul_sub]
  congr 1
  omega

#print axioms equivalent
end FieldFactor
