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
fn uses_a_proper_subspan() {
    let mut src = array![70, 20, 30, 40];
    let dst = first(src.span().slice(1, 2));
    src.append(100);
    assert(dst.len() == 1 && *dst.at(0) == 23, 'wrong subspan');
    assert(src.len() == 5 && *src.at(4) == 100, 'source escaped');
}

#[test]
#[should_panic]
fn empty_panics_during_read() {
    first(array![].span());
}

#[test]
fn wraps_as_a_field_element() {
    let dst = first(array![-1].span());
    assert(*dst.at(0) == 2, 'field changed');
}

// Retaining the owned value after snapshot must reject the optimization.
#[inline(never)]
fn mutate(mut input: Span<felt252>) -> Array<felt252> {
    let mut cur = array![];
    while let Some(v) = input.pop_front() {
        cur.append(*v);
    }
    let mut n: u32 = 3;
    while n != 0 {
        let x = *cur.span().at(0);
        cur.append(x + 1);
        n -= 1;
    }
    cur
}

#[test]
fn mutable_copy_is_distinct() {
    let mut src = array![11, 12, 13];
    let dst = mutate(src.span());
    src.append(99);
    assert(*dst.at(3) == 12 && *dst.at(5) == 12 && *src.at(3) == 99, 'write alias');
}
