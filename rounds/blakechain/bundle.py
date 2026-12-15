"""Pack independently hashed node inputs, without any signing or key-generation material."""
from pathlib import Path
from hashlib import sha256
import json
import sys
import re
import subprocess
import zipfile
from audit import HERE, NAMES, PIN, digest, check

def encoded(data):
    return (json.dumps(data,sort_keys=True,indent=2)+'\n').encode()

def vectors(jezero):
    def show(p):
        return subprocess.check_output(['git','-C',jezero,'show',PIN+':'+p])
    cairo=show('contracts/shrincs_golf/src/blake_vectors.cairo').decode()
    fixtures=[]
    for suffix,tag in [('',''),('-message-1','_ONE'),('-message-5','_FIVE'),('-message-8','_EIGHT')]:
        x=json.loads(show('vectors/shrincs-golf/blake2s'+suffix+'.json'))
        b=bytes.fromhex(x['signature'])
        words=[hex(int.from_bytes(b[i:i+31],'big')) for i in range(0,len(b),31)]
        table=cairo.split('pub const SIGNATURE'+tag+':')[1].split('];')[0]
        check(len(b)==2758 and words==[hex(int(y,16)) for y in re.findall(r'0x[0-9a-f]+',table)],'signature')
        key=hex(int(x['publicKey'],16))
        msg=hex(int(x['message'],16))
        for field,value in [('PUBLIC_KEY',key),('MESSAGE',msg)]:
            raw=cairo.split('pub const '+field+tag+':')[1].split(';')[0].split('=')[1].strip()
            check(hex(int(raw,16))==value,field)
        fixtures.append(dict(constructor_calldata=[key],transaction_hash=msg,signature=words,
                             is_valid_signature_calldata=[msg,hex(len(words)),*words]))
    return fixtures

def build(root,jezero,dest):
    def read(path):
        return json.loads((HERE/path).read_bytes())
    audit=read('audit.json')
    cases=[('stock','stock',audit['results']['stock']),('integrated','main',audit['results']['main']),
           ('portable','portable',read('portable.json')['results'])]
    cases += [(label,path+'/classes',read(src)) for label,path,src in [
        ('chain','firstrun','simulated.json'),('rank','rankdata','ranks/first.json'),
        ('decoded','mixdata','ranks/mix.json'),('paired','pairdata','frames/paired.json')]]
    info=dict(jezero=PIN,stock=audit['revisions']['stock'],integrated=audit['revisions']['main'],
              compiler_patch=digest(HERE/'compiler.patch'),classes={})
    files={'vectors.json':encoded(vectors(jezero)),'SPEC.md':(HERE/'SPEC.md').read_bytes()}
    for name,directory,receipt in cases:
        d=root/directory
        hashes=json.loads(subprocess.check_output(['node',HERE/'hash.cjs',jezero,d]))
        check(hashes==receipt['classes'],'hash mismatch')
        for f in ('casm.json','sierra.json'):
            check(digest(d/f)==receipt['files'][f],f)
            files[name+'/'+f]=(d/f).read_bytes()
        summary=json.loads((d/'class.json').read_text())
        check(summary['abi']==audit['results']['stock']['abi'],'ABI')
        prototype='results' in receipt
        tests=receipt['results']['sim'] if prototype else receipt['tests']
        row,=[v for k,v in tests.items() if k.endswith('::'+NAMES[0])]
        check(bool(summary['unsupported'])==prototype,'allowlist')
        info['classes'][name]=dict(sierra_class_hash=hashes['sierra'],compiled_class_hash=hashes['compiled'],
            requires_experimental_extension_4=prototype,sierra_words=summary['sierra'],
            casm_words=summary['bytecode'],sha256=receipt['files'],test_runner=row)
    files['manifest.json']=encoded(info)
    files['README.md']=b'''# Jezero test inputs for local node benchmarks

Use portable for the optimized existing-VM account. Stock and integrated
compile the unmodified source. Chain, rank, decoded and paired are
experimental. They require the proposed extension 4, a matching allowlist
and validation rules. Paired is the full experimental combination.

Each fixture signs a fixed transaction hash. In a local harness supply that
exact hash, version 3, the account as its own transaction account and zero
caller. Pass the 89 signature felts as transaction signature. Alternatively
call is_valid_signature with its supplied calldata. These are deterministic
test vectors, not signatures on a new live transaction. Test runner costs
include setup. No network action has been taken.
'''
    with zipfile.ZipFile(dest,'x') as z:
        for name,content in sorted(files.items()):
            z.writestr(zipfile.ZipInfo(name),content,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    with zipfile.ZipFile(dest) as z:
        check(z.testzip() is None and all(z.read(k)==v for k,v in files.items()),'zip readback')
    print(digest(dest))
    (dest.parent/'shrincs-manifest.json').write_bytes(files['manifest.json'])
if __name__=='__main__':build(*(Path(x).resolve() for x in sys.argv[1:]))
