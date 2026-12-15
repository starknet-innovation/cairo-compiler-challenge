"""Compare compiled word operations with independent integer frames at their boundaries."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from capture import HERE, B, manifest, read, check
from audit import parse, ENV
from assurance.checked import Call, Pointer, relation

MASK=(1<<128)-1
ADDRESS=(1<<64)-1


def node(x):
    return tuple((x>>k)&0xffffffff for k in range(0,129,32))


def block(kind,layer,index,depth,step,x,y):
    mask=(x>>128)+2*(y>>128)
    h=(kind<<8)+(layer<<12)+(index<<16)+(depth<<28)+((step&127)<<33)+(mask<<40)
    msg=h.to_bytes(8,'little')+ADDRESS.to_bytes(8,'little')
    msg+=(x&MASK).to_bytes(16,'little')+(y&MASK).to_bytes(16,'little')+bytes(16)
    return int.from_bytes(hashlib.blake2s(msg).digest(),'little')


def cases():
    items=[]
    def case(s):
        items.append(f'#[test]\n#[available_gas(100000000)]\nfn boundary_{len(items)}() {{\n{s}\n}}\n')
    u=(1<<129)-1
    for layer in [0,1,2,3,14]:
        for k in [0,1,2,3]:
            x=(k&1)<<128|MASK
            y=(k>>1)<<128|1
            value=block(4,layer,4095,3,0,x,y)
            reduced=(value%(1<<121))+(((value>>128)% (1<<64))%135)*(1<<121)
            case(f'''    let pair = [chain_state({x}),chain_state({y})];
    let result = merge_guard(address({ADDRESS},{layer}),4,4095,3,pair);
    assert_eq!(chain_value(result),{reduced});''')
    for height in [0,8,15]:
        for nonce in [0,127,128,4294967295]:
            v=block(2,3,4095,height,nonce,MASK,1)
            reduced=(v%(1<<120))+(((v>>128)%(1<<64))%135)*(1<<120)
            case(f'''    let result = branch_hash(address({ADDRESS},3),2,4095,{height},{nonce},{MASK},1);
    assert_eq!(branch_node(result),{reduced});
    assert_eq!(public_root(result),{v&MASK});''')
    for layer in [0,1,2,3,14]:
        ordinary=18+layer%2
        for depth in ([0,2,3] if layer==14 else [0,15,16,ordinary-1,ordinary,ordinary+1,ordinary+2]):
            kind=3 if layer==14 else 0
            end=19 if kind else (53 if layer%2==0 else 42)
            count=0 if kind or depth<ordinary else (ordinary+1)//2
            rows=tuple(node(u-i)+node((i%2)<<128|i) for i in range(count))
            lo=(kind<<8)+(layer<<12)+(4095<<16)+((depth%16)<<28)
            for start in (0,1,end-1,end):
                desc=(lo,depth//16,4294967295,4294967295,start,end,count,*node(u))
                result=relation(Call(desc,rows,Pointer(0,0),Pointer(0,10*count),Pointer(1,0)))
                expected=sum(word<<(32*i) for i,word in enumerate(result.output))
                init=f'address({ADDRESS},{layer}),4095,{depth},{start},{end},chain_state({u})'
                args=','.join('['+','.join(map(str,r))+']' for r in rows)
                expr=f'guard({init})' if kind else f'column({init},@array![{args}])'
                case(f'    assert_eq!(chain_value({expr}),{expected});')
    return items


def run(root):
    items=cases()
    add='\n'.join(items)
    log=dict(oracle_sha256=hashlib.sha256(add.encode()).hexdigest(),tests=len(items),arms={})
    for label,binname in [('ordinary','main'),('both','sim')]:
        with TemporaryDirectory() as t:
            out=Path(t)
            src=root/'fusion/round'/label
            check(manifest(src)==read(HERE/(label+'.json'))['inputs'],'input')
            shutil.copytree(src,out/'app')
            with (out/'app/src/hash/blake2s.cairo').open('a') as f:
                f.write('\n'+add)
            cwd=root.parent.parent/'chaincompiler' if binname=='main' else root/'adapter/client'
            text=subprocess.check_output([root/binname/'observe','blake2s',out/'app','--starknet','',out],
                                         cwd=cwd,env=ENV,text=True)
            counts=parse(text,20+len(items))
            prefix='sdk_shrincs_golf::hash::blake2s::boundary_'
            check(all(prefix+str(i) in counts for i in range(len(items))),label)
            log['arms'][label]=dict(log_sha256=hashlib.sha256(text.encode()).hexdigest(),passed=len(counts))
    print(json.dumps(log,sort_keys=True,indent=2))


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
