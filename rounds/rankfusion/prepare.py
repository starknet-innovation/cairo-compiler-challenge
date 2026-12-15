"""Generate a portable WOTS inverse search in a fresh copy of the paired source."""
from pathlib import Path
from bisect import bisect_left
import re
import shutil
import sys


def read(src, name):
    match = re.search(r'pub const '+name+r': \[u\d+; (\d+)\] = \[([^\]]+)\];', src)
    values = [int(x) for x in match[2].split(',') if x.strip()]
    assert len(values) == int(match[1])
    return values


def array(name, values, ty):
    data = '\n'.join('    '+', '.join(map(str,values[i:i+10]))+',' for i in range(0,len(values),10))
    return f'pub const {name}: [{ty}; {len(values)}] = [\n{data}\n];\n'


def prepare(source,dest,bins=256):
    if not __debug__ or bins != 256:
        raise ValueError("checked 256-bucket variant only")
    shutil.copytree(source,dest)
    table=dest/'src/wots/wots_table.cairo'
    t=table.read_text()
    for width in [43,54]:
        cdf=read(t,'CDF_'+str(width))
        starts=read(t,'ROW_OFFSETS_'+str(width))
        lookup=[]
        rows=[]
        for size,row in enumerate(starts):
            unit=(width**size+bins-1)//bins
            rows.append((row,len(lookup),unit))
            if 2 <= size <= 10:
                assert cdf[row+size*(width-1)] == width**size
                lookup.extend(bisect_left(cdf,lower+1,row,row+1+size*(width-1))
                              for lower in range(0,width**size,unit))
        t+='\n'+array('INDEX_'+str(width),lookup,'u32')+array('META_'+str(width),rows,'(u32, u32, u64)')
        assert cdf[starts[10]-1]==0
        # count() now always subtracts the cell immediately to the left.
        # The final row was previously unpadded and is used only for count().
        cdf.insert(starts[11],0)
        starts[11]+=1
        for key,values,ty in [('ROW_OFFSETS_'+str(width),starts,'u32'),('CDF_'+str(width),cdf,'u64')]:
            a=t.index('pub const '+key+':')
            b=t.index('];',a)+2
            t=t[:a]+array(key,values,ty)+t[b:]
    for name in ('SPLIT_0','SPLIT_1','SPLIT_3'):
        values=read(t,name)
        a=t.index('pub const '+name+':')
        b=t.index('];',a)+2
        t=t[:a]+array(name,values+[values[-1]]*(512-len(values)),'u128')+t[b:]
    table.write_text(t)
    p=dest/'src/wots.cairo'
    s=p.read_text().replace('use wots_table::{','use wots_table::{INDEX_43, INDEX_54, META_43, META_54, ')
    s=s.replace('    width: u32,','''    width: u32,
    meta: Span<(u32, u32, u64)>,
    index: Span<u32>,''')
    for width in [43,54]:
        s=s.replace(f'let offsets = ROW_OFFSETS_{width};', f'let meta = META_{width};\n        let index = INDEX_{width};\n        let offsets = ROW_OFFSETS_{width};')
        s=s.replace(f'Counts {{ width: {width},',f'Counts {{ width: {width}, meta: meta.span(), index: index.span(),')
    # Positions in the paired decoder delimit the old search only.
    i=s.index('fn unrank_half')
    j=s.index('    while size != 1',i)
    l=s.index('        let low = origin - pos;',j)
    m=s.index('    digits.append(sum);',l)
    s=s[:i]+'''#[inline(never)]
fn seek(table: Counts, target: u64, origin: u32) -> u32 {
    let mut pos = origin;
    let mut stride = 32;
    while stride != 0 {
        let probe = pos - stride;
        if *table.prefix.at(probe) >= target {
            pos = probe;
        }
        let probe = pos - stride / 2;
        if *table.prefix.at(probe) >= target {
            pos = probe;
        }
        let probe = pos - stride / 4;
        if *table.prefix.at(probe) >= target {
            pos = probe;
        }
        stride /= 8;
    }
    pos
}

'''+s[i:j]+'''    while size != 2 {
        size -= 1;
        let (row, base, unit) = *table.meta.at(size);
        let origin = row + sum;
        let target = *table.prefix.at(origin) - rank;
        let key: u32 = ((target - 1) / unit).try_into().unwrap();
        let candidate = *table.index.at(base + key);
        let top = *table.prefix.at(candidate);
        let (pos, after) = if top >= target {
            (candidate, top)
        } else {
            let next = candidate + 1;
            let upper = *table.prefix.at(next);
            if upper >= target {
                (next, upper)
            } else {
                let exact = seek(table, target, origin);
                (exact, *table.prefix.at(exact))
            }
        };
'''+s[l:m].replace('*table.prefix.at(pos)','after')+'''    let last = core::cmp::min(sum, table.width - 1) - TryInto::<u64,u32>::try_into(rank).unwrap();
    digits.append(sum - last);
    digits.append(last);
'''+s[m+len('    digits.append(sum);'):]
    a=s.index('#[inline(always)]\nfn cdf(')
    b=s.index('#[inline(never)]',a)
    s=s[:a]+"""#[inline(always)]
fn count(table: Counts, size: u32, sum: u32) -> u64 {
    let pos = *table.offsets.at(size) + sum;
    *table.prefix.at(pos) - *table.prefix.at(pos - 1)
}

"""+s[b:]
    a=s.index('    let mut low = 0;')
    b=s.index('    let offset = if left_sum',a)
    s=s[:a]+"""    let low = 0_u32;
"""+''.join(f"""    let candidate = low + {stride};
    let low = if rank >= *splits.at(candidate - 1) {{ candidate }} else {{ low }};
""" for stride in [256,128,64,32,16,8,4,2,1])+"""    let left_sum = low;
"""+s[b:]
    p.write_text(s.replace("fn wots_digits(", "#[inline(always)]\nfn wots_digits(").replace("pub(crate) fn decode_wots", "#[inline(always)]\npub(crate) fn decode_wots"))


if __name__=='__main__':prepare(Path(sys.argv[1]),Path(sys.argv[2]),*map(int,sys.argv[3:]))
