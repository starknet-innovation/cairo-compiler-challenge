#[inline(never)]
fn scalar(mut xs: Span<felt252>, mut dst: Array<felt252>) -> Array<felt252> {
    while let Some(x) = xs.pop_front() {
        dst.append(*x);
    }
    dst
}

#[inline(never)]
fn chunks(mut xs: Span<felt252>, mut dst: Array<felt252>) -> (Span<felt252>, Array<felt252>) {
    while let Some(chunk) = xs.multi_pop_front::<4>() {
        let [a, b, c, d] = (*chunk).unbox();
        dst.append(a);
        dst.append(b);
        dst.append(c);
        dst.append(d);
    }
    (xs, dst)
}

#[inline(never)]
fn zip(
    mut xs: Span<felt252>, mut ys: Span<felt252>, mut a: Array<felt252>, mut b: Array<felt252>,
) -> (Array<felt252>, Array<felt252>) {
    while let Some(x) = xs.pop_front() {
        let y = *ys.pop_front().unwrap();
        let z = *ys.pop_front().unwrap();
        a.append(*x + y);
        b.append(*x - z);
    }
    (a, b)
}

#[test]
fn check_every_tail() {
    let data = array![0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17];
    for n in 0..18_u32 {
        let xs = data.span().slice(1, n);
        let result = scalar(xs, array![300, 301]);
        assert(result.len() == n + 2 && *result.at(1) == 301, 'scalar lengths');
        let (tail, dst) = chunks(xs, array![100, 101]);
        let count = n - n % 4;
        assert(tail.len() == n % 4 && dst.len() == count + 2, 'chunk lengths');
        assert(*dst.at(0) == 100 && *dst.at(1) == 101, 'prefix');
        for k in 0..n {
            let orig = *data.at(k + 1);
            assert(*result.at(k + 2) == orig, 'scalar order');
            let actual = if k < count { *dst.at(k + 2) } else { *tail.at(k - count) };
            assert(orig == actual, 'chunk order');
        }
    }
}

#[test]
fn both_destinations() {
    let (a, b) = zip(array![3, 8, 15].span(), array![1, 2, 3, 4, 5, 6].span(), array![7], array![]);
    assert(a == array![7, 4, 11, 20], 'first');
    assert(b == array![1, 4, 9], 'second');
}

#[test]
#[should_panic]
fn short_on_second_iteration() {
    zip(array![1, 2].span(), array![1, 2, 3].span(), array![], array![]);
}

#[test]
#[should_panic]
fn short_on_first_iteration() {
    zip(array![1, 2].span(), array![1].span(), array![], array![]);
}

#[test]
fn empty_stops_before_extra_read() {
    let (a, b) = zip(array![].span(), array![].span(), array![7], array![8]);
    assert(a == array![7] && b == array![8], 'empty');
}
