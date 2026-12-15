"""Bind node fixtures to the Sierra and compiled hashes in the measured rounds."""
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from capture_chunk import B, FRAMES, HERE, NAMES, PACK, check, digest, encoded, read, vectors


def package(root, build, codec, j, dest):
    report = read(HERE/'results.json')
    prev = read(PACK/'results.json')
    stock = read(B/'audit.json')['results']['stock']
    classes = {}
    data = {'vectors.json':encoded(vectors(j)), 'SPEC.md':(HERE/'SPEC.md').read_bytes(),
            'dynamic-spec.md':(B/'SPEC.md').read_bytes(),
            'allow-chunk.json':(build/'chunk-out/allow.json').read_bytes(),
            'README.md': (HERE/'NODE.md').read_bytes()}
    selectors = lambda entry: {k:[x['selector'] for x in v] for k,v in entry.items()}
    for name, path, record, compiler, kind in [
        ('stock',root/'stock',stock,report['stock'],'ordinary'),
        ('frames',root/'fusion/round/ordinary-out',read(FRAMES/'ordinary.json'),
         '953a81ec181d48684dd4ba1b85e6357a47274213','ordinary'),
        ('codec',codec/'ordinary/classes',prev['ordinary'],
         '953a81ec181d48684dd4ba1b85e6357a47274213','ordinary'),
        ('chunk', build/'chunk-out',report['chunk'],report['compiler'],'native_chunk'),
        ('packed', build/'packed-out',report['packed'],report['compiler'],'native_chunk'),
        ('simulated',codec/'both/classes',prev['both'],
         subprocess.check_output(['git','rev-parse','HEAD'],cwd=root.parent.parent/'chaincasm',
                                 text=True).strip(),'extension_4'),
    ]:
        meta = read(path/'class.json')
        check(meta['abi']==stock['abi'] and selectors(meta['entries'])==selectors(stock['entries']),name)
        check((meta['unsupported'] is None) == (kind=='ordinary'), 'policy')
        if kind == 'native_chunk':
            check(meta['unsupported'] == record['unsupported'], 'chunk policy')
            check((path/'allow.json').read_bytes()==data['allow-chunk.json'], 'list')
            check(read(path/'casm.json')==read(path/'recompiled.json'), 'recompile')
        hashes = json.loads(subprocess.check_output(['node',B/'hash.cjs',j,path]))
        check(hashes == record['classes'], 'hash')
        for file, sha in record['files'].items():
            check(digest(path/file) == sha, name)
            data[name+'/'+file] = (path/file).read_bytes()
        result = report['results'][name] if name in report['results'] else record['results']
        row, = [v for k,v in result['tests'].items() if k.endswith('::'+NAMES[0])]
        classes[name]=dict(**hashes,sha256=record['files'],compiler=compiler,profile=kind,
                           sierra_words=meta['sierra'],casm_words=meta['bytecode'],test_runner=row)
    data['classes.json']=encoded(classes)
    with ZipFile(dest,'x') as z:
        for file,content in sorted(data.items()):
            z.writestr(ZipInfo(file),content,compress_type=ZIP_DEFLATED)
    with ZipFile(dest) as z:
        check(z.testzip() is None and data=={n:z.read(n) for n in z.namelist()},'zip mismatch')
    return classes


if __name__=='__main__':
    args=[Path(p).resolve() for p in sys.argv[1:]]
    result=package(*args)
    out=HERE/'classes.json'
    if out.exists():
        check(result==read(out),'manifest')
    else:
        out.write_bytes(encoded(result))
    print(digest(args[-1]))
