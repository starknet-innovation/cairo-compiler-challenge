// Independent early and late checked consumers with a shared constant.
const LIMIT: u128 = 0x1ffffffff;
const TOO_BIG: u128 = 0x200000000;

#[inline(never)]
fn checked(x: u128, y: u128, z: u128) -> u128 {
    (LIMIT - x) ^ (LIMIT - y) ^ (LIMIT - z)
}

#[test]
fn boundary() {
    assert(checked(0, LIMIT, 1) == 1, 'boundary');
    assert(checked(1, 2, 3) == LIMIT, 'mixed');
}

#[test]
#[should_panic(expected: ('u128_sub Overflow',))]
fn first_exit() {
    checked(TOO_BIG, 0, 0);
}

#[test]
#[should_panic(expected: ('u128_sub Overflow',))]
fn second_exit() {
    checked(1, TOO_BIG, 0);
}

#[test]
#[should_panic(expected: ('u128_sub Overflow',))]
fn final_exit() {
    checked(LIMIT, 0, TOO_BIG);
}
