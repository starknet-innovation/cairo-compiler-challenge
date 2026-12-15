"""Produce a bounded power-of-two descent in a private Jezero source copy."""
from pathlib import Path
import re
import shutil
import sys

def read(src,name):
    match=re.search(r'pub const '+name+r': \[u\d+; (\d+)\] = \[([^\]]+)\];',src)
    values=[int(x) for x in match[2].split(',') if x.strip()]
    assert len(values)==int(match[1])
    return values

def change(src,name,values,ty):
    pos=src.index('pub const '+name+':')
    end=src.index('];',pos)+2
    data='\n'.join('    '+', '.join(map(str,values[i:i+10]))+',' for i in range(0,len(values),10))
    return src[:pos]+f'pub const {name}: [{ty}; {len(values)}] = [\n{data}\n];'+src[end:]

def prepare(source,dest):
    shutil.copytree(source,dest)
    table=dest/'src/wots/wots_table.cairo'
    s=table.read_text()
    for width in [43,54]:
        prefix='CDF_'+str(width)
        index='ROW_OFFSETS_'+str(width)
        old=read(s,prefix)
        offsets=read(s,index)+[len(old)]
        new=[]
        starts=[]
        for row,(a,b) in enumerate(zip(offsets,offsets[1:])):
            assert b-a==1+row*(width-1)
            # The two final rows are also used by count() which needs no padding.
            if 0<row<=10:
                new.extend([0]*63)
            starts.append(len(new))
            new.extend(old[a:b])
            if 0<row<=10:
                new.extend([old[b-1]]*(width-1))
        s=change(change(s,prefix,new,'u64'),index,starts,'u32')
    table.write_text(s)
    p=dest/'src/wots.cairo'
    s=p.read_text()
    i=s.index('    let digit_max')
    j=s.index('        digits.append(low);',i)
    s=s[:i]+'''    while size != 1 {
        size -= 1;
        let row = *table.offsets.at(size);
        let origin = row + sum;
        let target = *table.prefix.at(origin) - rank;
        let pos = origin;
'''+''.join(f'''        let probe = pos - {step};
        let pos = if *table.prefix.at(probe) >= target {{ probe }} else {{ pos }};
''' for step in [32,16,8,4,2,1])+'''        let low = origin - pos;
        sum = pos - row;
        rank = *table.prefix.at(pos) - target;
'''+s[j:]
    p.write_text(s)
if __name__=='__main__':prepare(*map(Path,sys.argv[1:]))
