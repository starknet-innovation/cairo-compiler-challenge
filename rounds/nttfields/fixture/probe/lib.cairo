// Independent producer and reader, using a different divisor, chunk width and integer size.
#[inline(never)]
fn residues(xs: Span<felt252>, mut indexes: Span<u16>) -> Array<felt252> {
    let mut out = array![];
    while let Some(index) = indexes.pop_front() {
        let x: u128 = (*xs.at((*index).into())).try_into().unwrap();
        out.append((x % 251_u128).into());
    }
    out
}

#[inline(never)]
fn collect(xs: Span<felt252>, indexes: Span<u16>) -> felt252 {
    let vals = residues(xs, indexes);
    let mut rest = vals.span();
    let mut total = 0;
    while let Some(chunk) = rest.multi_pop_front::<2>() {
        let [u, v] = (*chunk).unbox();
        let x: u8 = u.try_into().unwrap();
        let y: u8 = v.try_into().unwrap();
        total += 2 * x.into() + y.into();
    }
    total
}

#[test]
fn order_and_tail() {
    let xs = array![0,250,251,252,502,752];
    let indices = array![5,3,4,1,2];
    assert(collect(xs.span(), indices.span()) == 751, 'order');
    assert(collect(xs.span(), array![1].span()) == 0, 'short');
    assert(collect(xs.span(), array![].span()) == 0, 'empty');
    // The original wide producer remains callable independently.
    let mut values = residues(xs.span(), indices.span());
    assert(values.pop_front() == Some(250), 'wire');
}

#[test]
#[should_panic]
fn reject_wide() {
    let xs = array![0, 0x100000000000000000000000000000000];
    collect(xs.span(), array![0,1].span());
}

#[test]
#[should_panic]
fn reject_bad_index() {
    collect(array![0].span(), array![0, 0, 1].span());
}

#[inline(never)]
fn distance(a: u16, b: u16) -> u16 {
    if a >= b { a - b } else { b - a }
}

#[test]
fn endpoints() {
    assert(distance(0, 65535) == 65535, 'low');
    assert(distance(65535, 0) == 65535, 'high');
    assert(distance(65535, 65535) == 0, 'equal');
}

// The existing hoister can repurpose the a slot as a+b without
// changing its type or the number of parameters.
#[inline(never)]
fn combine(xs: Span<felt252>, indexes: Span<u16>, a: felt252, b: felt252) -> felt252 {
    let vals = residues(xs, indexes);
    let mut rest = vals.span();
    let mut total = 0;
    while let Some(chunk) = rest.multi_pop_front::<2>() {
        let [u, v] = (*chunk).unbox();
        let x: u8 = u.try_into().unwrap();
        let y: u8 = v.try_into().unwrap();
        total += 2 * x.into() + y.into() + ((a + b) + b);
    }
    total
}

#[test]
fn preserve_hoisted_scalar() {
    let xs = array![1, 2, 3, 4];
    let indexes = array![0, 1, 2, 3];
    assert(combine(xs.span(), indexes.span(), 2, 3) == 30, 'hoist');
}

// This producer can emit 256. Its reader's u8 check is essential.
#[inline(never)]
fn wider(xs: Span<felt252>, mut indexes: Span<u16>) -> Array<felt252> {
    let mut out = array![];
    while let Some(index) = indexes.pop_front() {
        let x: u128 = (*xs.at((*index).into())).try_into().unwrap();
        out.append((x % 257_u128).into());
    }
    out
}

#[inline(never)]
fn checked(xs: Span<felt252>, indexes: Span<u16>) -> felt252 {
    let vals = wider(xs, indexes);
    let mut rest = vals.span();
    let mut total = 0;
    while let Some(chunk) = rest.multi_pop_front::<2>() {
        let [u, v] = (*chunk).unbox();
        let x: u8 = u.try_into().unwrap();
        let y: u8 = v.try_into().unwrap();
        total += 2 * x.into() + y.into();
    }
    total
}

#[test]
#[should_panic]
fn reject_narrow_lane() {
    checked(array![255, 256].span(), array![0, 1].span());
}

#[inline(never)]
fn mixed(xs: Span<felt252>, indexes: Span<u16>) -> felt252 {
    let vals = residues(xs, indexes);
    let mut rest = vals.span();
    let mut total = 0;
    while let Some(chunk) = rest.multi_pop_front::<2>() {
        let [u, v] = (*chunk).unbox();
        let x: u8 = u.try_into().unwrap();
        let y: u16 = v.try_into().unwrap();
        total += 2 * x.into() + y.into();
    }
    total
}

#[test]
fn mixed_lane_widths() {
    assert(mixed(array![249, 250].span(), array![0, 1].span()) == 748, 'lanes');
}
