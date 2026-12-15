// Portable typed implementation of the paired descriptor.
// Rejection is a Cairo panic. The valid path needs only stock libfuncs.
fn blake2s_chain(input: Box<[u32; 12]>, ends: @Array<[u32; 10]>) -> Box<[u32; 5]> {
    let [header_low, header_high, address_low, address_high, start, end, pairs,
         a, b, c, d, high] = input.unbox();
    assert(header_high <= 1 && high <= 1 && header_low % 256 == 0, 'CHAIN_HEADER');
    assert(start <= end && end <= 53, 'CHAIN_RANGE');
    let kind = header_low / 256 % 16;
    let layer = header_low / 4096 % 16;
    let depth = header_low / 0x10000000 + 16 * header_high;
    let ordinary = 18 + layer % 2;
    if kind == 3 {
        assert(layer <= 14 && depth <= 3 && end <= 19 && pairs == 0, 'CHAIN_GUARD');
    } else {
        assert(kind == 0 && layer < 4 && depth < ordinary + 3, 'CHAIN_WOTS');
        assert(layer % 2 == 0 || end <= 42, 'CHAIN_LIMIT');
        let count = if depth < ordinary { 0 } else { (ordinary + 1) / 2 };
        assert(pairs == count, 'CHAIN_PAIRS');
    }
    assert(ends.len() == pairs, 'CHAIN_LENGTH');
    for row in ends.span() {
        let [_, _, _, _, l, _, _, _, _, r] = *row;
        assert(l <= 1 && r <= 1, 'CHAIN_ROW');
    }
    let frame = ChainFrame {
        header_low, header_high, address_low, address_high, iv: initial_state(),
    };
    let mut state = ChainState { a, b, c, d, high };
    let mut step: felt252 = start.into();
    let limit: felt252 = end.into();
    if pairs == 0 {
        if kind == 3 && layer == 14 && depth == 2 && start == 0 && end != 0 {
            state = extend_one(frame, 0, state, true);
            step = 1;
        }
        while step != limit {
            state = extend_one(frame, step, state, false);
            step += 1;
        }
    } else if start != end {
        let mut index = (3 * (depth - ordinary) + (end - start) - 1) % pairs;
        while step != limit {
            let [la, lb, lc, ld, lh, ra, rb, rc, rd, rh] = *ends.at(index);
            let left = ChainState { a: la, b: lb, c: lc, d: ld, high: lh };
            let right = ChainState { a: ra, b: rb, c: rc, d: rd, high: rh };
            state = extend_three(frame, step, state, left, right);
            index = if index == 0 { pairs - 1 } else { index - 1 };
            step += 1;
        }
    }
    BoxTrait::new([state.a, state.b, state.c, state.d, state.high])
}
