// The first reader borrows a cursor. Only its later trips own replacements.
#[inline(never)]
fn first(mut input: Span<felt252>) -> Array<felt252> {
    let mut cur = array![];
    while let Some(v) = input.pop_front() {
        cur.append(*v);
    }
    let mut n: u32 = 3;
    while n != 0 {
        let x = *cur.span().at(0);
        cur = array![x + 1];
        n -= 1;
    }
    cur
}

#[test]
#[available_gas(20000000)]
fn sees_charge() {
    let data = array![1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16].span();
    let before = core::testing::get_available_gas();
    let out = first(data);
    let after = core::testing::get_available_gas();
    assert(*out.at(0) == 4, 'output');
    assert(before > after + 20000, 'copy was not charged');
}

#[test]
#[available_gas(24000)]
#[should_panic(expected: ('Out of gas',))]
fn insufficient() {
    let data = array![1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16].span();
    let out = first(data);
    assert(*out.at(0) == 4, 'output');
}
