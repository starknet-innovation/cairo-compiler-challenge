#[inline(never)]
fn offset_difference(w: felt252, x: felt252, c: felt252, y: felt252) -> felt252 {
    w * x + c - w * y
}

#[inline(never)]
fn shared(w: felt252, x: felt252, c: felt252, y: felt252) -> (felt252, felt252, felt252, felt252) {
    let left = w * x;
    let sum = left + c;
    let right = w * y;
    (sum - right, left, sum, right)
}

#[inline(never)]
fn distinct(w: felt252, x: felt252, c: felt252, y: felt252, z: felt252) -> felt252 {
    w * x + c - z * y
}

#[test]
fn wraparound() {
    assert_eq!(offset_difference(-1, -3, -7, -9), -13);
    assert_eq!(offset_difference(123, 0, 9, 2), -237);
    assert_eq!(offset_difference(-1, 1, 1, -1), -1);
    assert_eq!(offset_difference(0, -1, -1, -1), -1);
}

#[test]
fn independent_and_shared() {
    assert_eq!(shared(3, 4, 5, 6), (-1, 12, 17, 18));
    assert_eq!(distinct(3, 4, 5, 6, 7), -25);
}

#[inline(never)]
fn checked(w: u32, x: u32, c: u32, y: u32) -> u32 {
    w * x + c - w * y
}

#[test]
#[should_panic]
fn cancellation_does_not_remove_overflow() {
    let _ = checked(4294967295, 2, 1, 2);
}
