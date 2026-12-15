"""Independent dynamic program, table certificates, differential tests, adverse inputs."""
from ast import literal_eval
from bisect import bisect_left
from collections import Counter
from itertools import accumulate
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from prepare import prepare, read
from compare import ENV, parse, replay


def oracle(width):
    rows = [[1]]
    for _ in range(11):
        next_row = [0] * (len(rows[-1]) + width - 1)
        for i, n in enumerate(rows[-1]):
            for digit in range(width):
                next_row[i + digit] += n
        rows.append(next_row)
    return rows


def check_rows(rows, source, stats):
    width = len(rows[1])
    starts = read(source, f'ROW_OFFSETS_{width}')
    cdf = read(source, f'CDF_{width}')
    lookup = read(source, f'INDEX_{width}')
    meta = literal_eval(re.search(rf'META_{width}: .*? = (\[[^;]+\]);', source)[1])
    assert len(meta) == len(starts) == 12
    consumed = 0
    for size in range(2, 12):
        row = starts[size]
        values = list(accumulate(rows[size]))
        assert cdf[row - 1:row + len(values)] == [0] + values
        if size == 11:
            continue
        assert cdf[row - 63:row] == [0] * 63
        assert cdf[row+len(values):row+len(values)+width-1] == [values[-1]] * (width-1)
        start, base, unit = meta[size]
        assert (start, base) == (row, consumed)
        assert unit > 0 and unit < 2**64
        for lo in range(0, values[-1], unit):
            a = lookup[consumed]
            assert row <= a < row + len(values)
            assert cdf[a-1] <= lo < cdf[a]
            consumed += 1
        # Cover both ends of each next-digit bin, for every feasible total.
        for total in range(len(rows[size + 1])):
            past = 0
            for digit in range(max(0, total-len(values)+1), min(total+1, width)):
                remaining = total - digit
                mass = rows[size][remaining]
                for rank in {past, past + mass - 1}:
                    origin = row + total
                    t = cdf[origin] - rank
                    assert 0 < t < 2**64
                    a = lookup[base + (t - 1) // unit]
                    if cdf[a] >= t:
                        pos = a
                        stats['direct'] += 1
                    elif cdf[a+1] >= t:
                        pos = a + 1
                        stats['adjacent'] += 1
                    else:
                        stats['fallback'] += 1
                        pos = origin
                        for stride in (32, 4):
                            for probe in (stride, stride // 2, stride // 4):
                                if cdf[pos-probe] >= t:
                                    pos -= probe
                    assert (origin-pos, pos-row, cdf[pos]-t) == (digit, remaining, rank-past)
                past += mass
            assert past == rows[size+1][total]
    assert consumed == len(lookup)
    stats['buckets'] += consumed
    for total, count in enumerate(rows[2]):
        for rank in range(count):
            last = min(total, width-1) - rank
            assert 0 <= last < width and total-last == max(0, total-width+1)+rank
            stats['pairs'] += 1


def digits(rows, size, total, rank):
    result = []
    while size:
        size -= 1
        for d in range(len(rows[1])):
            if 0 <= total - d < len(rows[size]):
                count = rows[size][total-d]
                if rank < count:
                    result.append(d)
                    total -= d
                    break
                rank -= count
    assert total == rank == 0
    return result


def controls(layer, rows, source, stats):
    width = len(rows[1])
    right = 10 if width == 54 else 11
    total = [444, 400, 444, 399][layer]
    counts = [rows[11][i] * rows[right][total-i] for i in range(total+1)]
    splits = list(accumulate(counts))
    key = 0 if layer == 2 else layer
    padded = read(source, f'SPLIT_{key}')
    assert padded == splits + [splits[-1]] * (512-len(splits))
    for i, high in enumerate(splits):
        for rank in (high-counts[i], high-1):
            pos = 0
            for jump in [256,128,64,32,16,8,4,2,1]:
                if rank >= padded[pos+jump-1]:
                    pos += jump
            assert pos == i
            stats['split_endpoints'] += 1
    radix = splits[-1]
    limit = radix * 124275 * [45635,53159,45635,54132][layer]
    for rank in (radix, radix+1, 2**128-1):
        yield f'assert!(wots_digits({layer}, {rank}).is_none());'
    for word in (limit, limit+1, 2**144-1):
        yield f'assert!(decode_wots({layer}, {word}_u256).is_none());'
    # Exercise central and extreme bins, including long fallback paths.
    for rank in [0, 1, radix//2, radix-2, radix-1, splits[total//2]-1, splits[total//2]]:
        i = bisect_left(splits, rank+1)
        lr, rr = divmod(rank-splits[i]+counts[i], rows[right][total-i])
        result = digits(rows, 11, i, lr) + digits(rows, right, total-i, rr)
        yield f'assert_eq!(wots_digits({layer}, {rank}).unwrap(), array!{result});'
    yield f'assert!(decode_wots({layer}, {limit-1}_u256).is_some());'


def check(root):
    stats = Counter()
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        good = folder / 'generated'
        prepare(root / 'paired', good)
        tables = (good / 'src/wots/wots_table.cairo').read_text()
        models = {w: oracle(w) for w in (43, 54)}
        for width, rows in models.items():
            check_rows(rows, tables, stats)
            # A moved bucket lower bound must fail the table certificate.
            name = f'INDEX_{width}'
            a = read(tables, name)[0]
            head, tail = tables.split('pub const '+name+':')
            forged = head+'pub const '+name+':'+tail.replace(f'    {a},', f'    {a+1},', 1)
            assert forged != tables
            try:
                check_rows(rows, forged, Counter())
            except AssertionError:
                stats['forged_index_rejected'] += 1
            else:
                raise ValueError('accepted a modified table')
        additions = []
        for layer in range(4):
            lines = list(controls(layer, models[54 if layer % 2 == 0 else 43], tables, stats))
            for idx, line in enumerate(lines):
                additions.append(f'#[test]\n#[available_gas(100000000)]\n'
                                 f'fn rank_{layer}_{idx}() {{ {line} }}\n')
        stats['new_cairo_cases_per_arm'] = len(additions)
        metrics = {}
        for name, src in [('paired', root / 'paired'), ('candidate', good)]:
            work = folder / name
            shutil.copytree(src, work)
            with (work / 'src/wots.cairo').open('a') as f:
                f.write('\n' + '\n'.join(additions))
            out = folder / (name + '-out')
            out.mkdir()
            raw = subprocess.check_output([root/'sim/observe', 'blake2s', work, '--starknet',
                                           '', out], cwd=root/'adapter/client', text=True, env=ENV)
            tests = parse(raw, 20+len(additions))
            replay(out)
            metrics[name] = {k.split('::')[-1]: v for k, v in tests.items() if '::rank_' in k}
            assert len(metrics[name]) == len(additions)
        return dict(stats=stats, controls=metrics)


if __name__ == '__main__':
    if not __debug__:
        raise ValueError('assertions must be enabled')
    print(json.dumps(check(Path(sys.argv[1]).resolve()), sort_keys=True, indent=2))
