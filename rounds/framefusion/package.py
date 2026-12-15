"""Export ordinary and experimental classes as distinct local node fixtures."""
from capture import B, HERE, NAMES, read, check, digest
from bundle import encoded, vectors
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED
import json
import subprocess
import sys


def package(root, build, j, dest):
    refs=read(B/'classes.json')['classes']
    data={'SPEC.md':(B/'SPEC.md').read_bytes(), 'vectors.json':encoded(vectors(j))}
    classes={}
    for key,folder in [('stock',root/'stock'),('ordinary_frames',build/'ordinary_frames-out'),
                       ('ordinary',build/'ordinary-out'),('frames',build/'frames-out/classes'),
                       ('both',build/'both-out/classes')]:
        result=read(HERE/(key+'.json')) if key!='stock' else None
        meta=read(folder/'class.json')
        hashes=json.loads(subprocess.check_output(['node',B/'hash.cjs',j,folder]))
        if result:
            check(hashes==result['classes'],key)
            expected=result['files']
            tests=result['results']['sim' if meta['unsupported'] else 'tests']
            row,=[v for k,v in tests.items() if k.endswith('::'+NAMES[0])]
        else:
            ref=refs[key]
            check(hashes==dict(sierra=ref['sierra_class_hash'],compiled=ref['compiled_class_hash']),key)
            expected=ref['sha256']
            row=ref['test_runner']
        check(bool(meta['unsupported'])==(key in ('frames','both')), 'allowlist')
        check(meta['abi']==read(root/'stock/class.json')['abi'],'abi')
        for f,sha in expected.items():
            check(digest(folder/f)==sha,key)
            data[key+'/'+f]=(folder/f).read_bytes()
        classes[key]=dict(**hashes,sha256=expected,experimental_extension_4=bool(meta['unsupported']),
                          sierra_words=meta['sierra'],casm_words=meta['bytecode'],test_runner=row)
    data['classes.json']=encoded(classes)
    data['README.md']=b"""For use on a local test node with the exact transaction hash supplied.
Use stock as the upstream control, ordinary_frames for just the frame changes
and ordinary for the full portable combination. The ordinary pair was also
reproduced on the merged default compiler. The frames and both variants
require the proposed experimental extension 4, a new allowlist and matching
validation rules. Do not load either one on a standard node.

Use version 3, caller zero, the deployed account as transaction account, and
the supplied 89 felts as signature. Alternatively call is_valid_signature
with its supplied calldata. Public inputs only. Test costs include setup.
"""
    with ZipFile(dest,'x') as z:
        for name,content in sorted(data.items()):
            z.writestr(ZipInfo(name),content,compress_type=ZIP_DEFLATED)
    with ZipFile(dest) as z:
        check(z.testzip() is None and data=={n:z.read(n) for n in z.namelist()},'zip mismatch')
    print(digest(dest))
    return classes


if __name__=='__main__':
    classes=package(*(Path(s).resolve() for s in sys.argv[1:]))
    path=HERE/'classes.json'
    if path.exists():
        check(read(path)==classes,'class manifest drift')
    else:
        with path.open('xb') as f:
            f.write(encoded(classes))
