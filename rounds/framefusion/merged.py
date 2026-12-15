"""Do the newer compiler passes also help these ordinary BLAKE classes?"""
from capture import *
from link_audit import build


def run(root, tree, j, dest):
    check(subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip() ==
          '5dc08c62ab1aa82dae189f4433342c710b54ce2e','compiler revision')
    check(not subprocess.check_output(['git','status','--porcelain'],cwd=tree),'dirty')
    prior=read(HERE/'ordinary.json')
    check(manifest(root/'ordinary')==prior['inputs'],'source')
    build(tree,dest)
    result=inspect(dest,root/'ordinary',j,tree)
    check(result['abi']==prior['results']['abi'] and result['entries']==prior['results']['entries'],'ABI')
    print(result['traces'][NAMES[0]]['counters'],flush=True)
    if result!=prior['results']:
        history=[]
        for arm in 'ABBAABBA':
            if arm=='A':
                work=dest.parent/'prior'
                if not work.exists():
                    work.mkdir()
                    for n in ['export','observe']:
                        (work/n).symlink_to(root.parents[1]/'main'/n)
                data=inspect(work,root/'ordinary',j,tree.parent/'chaincompiler')
                check(data==prior['results'],'baseline')
            else:
                data=inspect(dest,root/'ordinary',j,tree)
                check(data==result,'counter drift')
            history.append([arm,digest((work if arm=='A' else dest)/'tests.log')])
        record=dict(samples=history,results=result)
    else:
        record=dict(identical=True)
    record.update(driver=digest(dest/'observe'),files=result['files'],classes=result['classes'])
    with (dest/'merged.json').open('x') as f:
        json.dump(record,f,sort_keys=True,indent=2)
        f.write('\n')


if __name__=='__main__':
    run(*(Path(x).resolve() for x in sys.argv[1:]))
