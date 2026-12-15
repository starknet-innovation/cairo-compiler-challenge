"""Check padding, rank intervals, endpoint probes and exact residual ranks."""
from pathlib import Path
import json
import sys
import tempfile
import subprocess
from prepare import prepare,read

def check(source,modified):
    checks=0
    for width in [43,54]:
        rows, offsets = (read(source,k+str(width)) for k in ('CDF_', 'ROW_OFFSETS_'))
        padded, starts = (read(modified,k+str(width)) for k in ('CDF_', 'ROW_OFFSETS_'))
        assert len(starts)==len(offsets)==12
        for size in range(12):
            limit=size*(width-1)
            base=offsets[size]
            origin=starts[size]
            row=rows[base:base+limit+1]
            assert all(a<b for a,b in zip(row,row[1:]))
            assert padded[origin:origin+len(row)]==row
            if size in (0,11):continue
            assert padded[origin-63:origin]==[0]*63
            assert padded[origin+limit+1:origin+limit+width]==[row[-1]]*(width-1)
            for total in range(limit+width):
                prefix=row[min(total,limit)]
                count=0
                for digit in range(max(0,total-limit),min(total,width-1)+1):
                    rest=total-digit
                    before=row[rest-1] if rest else 0
                    after=row[rest]
                    assert count==prefix-after
                    # All ranks inside this bin have the same digit. Exercise both ends.
                    for rank in {count,prefix-before-1}:
                        target=padded[origin+total]-rank
                        pos=origin+total
                        for stride in (32,16,8,4,2,1):
                            if padded[pos-stride]>=target:
                                pos-=stride
                        assert (origin+total-pos,pos-origin,padded[pos]-target)==(digit,rest,rank-count)
                        checks+=1
                    count+=after-before
                nextrow=offsets[size+1]
                assert count==rows[nextrow+total]-(rows[nextrow+total-1] if total else 0)
    return checks

if __name__=='__main__':
    if not __debug__:raise ValueError('assertions required')
    with tempfile.TemporaryDirectory() as t:
        root=Path(t)
        src=root/'original'
        path=Path('src/wots/wots_table.cairo')
        (src/path).parent.mkdir(parents=True)
        for f in (path,Path('src/wots.cairo')):
            (src/f).write_bytes(subprocess.check_output(['git','-C',sys.argv[1],'show',
                '43eb5c4cdb424fe5ca18fadb52fbabe0d2b13aeb:contracts/shrincs_golf/'+str(f)]))
        prepare(src,root/'padded')
        print(json.dumps({'rank_endpoints':check((src/path).read_text(),(root/'padded'/path).read_text())}))
