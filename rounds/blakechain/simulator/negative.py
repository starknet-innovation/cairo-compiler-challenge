"""Exercise the extension's fault path via compiled, used chain outputs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
import subprocess
import os

def run(root):
    sim=root/'sim/observe'
    env=dict(os.environ,RAYON_NUM_THREADS='1',NO_COLOR='1')
    cases={
        'identity':([0,0,1,2,0,0,0,1,2,3,4,1],[]),
        'too_long':([0,0,1,2,0,54,0,1,2,3,4,1],[]),
        'empty_bad_high':([0,0,1,2,0,0,0,1,2,3,4,2],[]),
        'reverse':([0,0,1,2,5,4,0,1,2,3,4,0],[]),
        'reserved':([1,0,1,2,0,0,0,1,2,3,4,1],[]),
        'wrong_kind':([512,0,1,2,0,0,0,1,2,3,4,1],[]),
        'high_depth':([0,2,1,2,0,0,0,1,2,3,4,1],[]),
        'short_table':([2<<28,1,1,2,0,1,9,1,2,3,4,1],[[0]*10]*8),
        'wrong_count':([2<<28,1,1,2,0,1,0,1,2,3,4,1],[]),
        'unused_row_high':([2<<28,1,1,2,0,1,9,1,2,3,4,1],[[0]*10]*8+[[0]*9+[2]]),
    }
    result={}
    with TemporaryDirectory() as tmp:
        tmp=Path(tmp)
        (tmp/'src').mkdir()
        (tmp/'cairo_project.toml').write_text('[crate_roots]\nprobe = "src"\n[config.global]\nedition = "2024_07"\n')
        for name,(desc,rows) in cases.items():
            (tmp/'src/lib.cairo').write_text('''#[allow(extern_outside_corelib)]
extern fn blake2s_chain(input: Box<[u32; 12]>, rows: @Array<[u32; 10]>) -> Box<[u32; 5]> nopanic;

#[test]
#[available_gas(100000000)]
fn checked_output() {
    let rows: Array<[u32; 10]> = array!'''+str(rows)+''';
    let words = blake2s_chain(BoxTrait::new('''+str(desc)+'''), @rows).unbox();
    let [a, b, c, d, high] = words;
    assert!(a == 1 && b == 2 && c == 3 && d == 4 && high == 1);
}
''')
            p=subprocess.run([sim,'blake2s',tmp,'--starknet','',tmp],env=env,
                cwd=root/'adapter/client',capture_output=True,text=True)
            text=p.stderr+p.stdout
            if name=='identity':
                if p.returncode or '1 passed; 0 failed' not in text: raise ValueError(text[:800])
                result[name]='accepted'
            else:
                if not p.returncode or 'probe::checked_output - Instruction should be an int' not in text:
                    raise ValueError((name,text[:800]))
                result[name]='invalid instruction'
    print(json.dumps(result,sort_keys=True,indent=2))

if __name__=='__main__':run(Path(sys.argv[1]).resolve())
