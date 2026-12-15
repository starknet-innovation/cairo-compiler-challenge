from pathlib import Path
import sys
import tempfile

HERE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(HERE.parent/'regions/contracts'))
from link import link

def build(tree,out):
    src=(HERE.parent/'flow/signature.rs').read_text()
    trace=(HERE/'trace.rs').read_text()
    trace=trace.replace('0usize;4','0usize;5').replace('let mut frames = Vec::new();','let mut frames = Vec::new(); let mut calls=Vec::new();')
    trace=trace.replace('if ext != 2 {continue;}','if ext!=2 && ext!=4 {continue;}')
    begin=trace.index('        assert_eq!(read(0,')
    trace=trace[:begin]+"""
        if ext==4 {
            assert_eq!(flags & !0x1f, 0x800);
            let mode=(flags >> 2)&7;
            assert!(mode==2 || mode==4);
            let desc=read(0,flags&1!=0);
            let start=read(1,flags&2!=0);
            let end=read(2,mode==2);
            let out=usize::try_from(cell(entry.ap)).unwrap();
            let words=|i,n| (i..i+n).map(|k|u32::try_from(cell(k)).unwrap()).collect::<Vec<_>>();
            calls.push(serde_json::json!({"before":frames.len()/96,"pc":pc,"instruction":format!("{instr:#x}"),
                "descriptor":words(desc,12),"start":start,"end":end,"rows":words(start,end-start),
                "out":out,"value":words(out,5)}));
            continue;
        }
"""+trace[begin:]
    trace=trace.replace('"counts":counts','"calls":calls,"counts":counts')
    src=src.replace('    let config = TestRunConfig',trace+'\n    let config = TestRunConfig')
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        f=Path(tmp)/'observe.rs'
        f.write_text(src)
        link(tree,out/'observe',driver=f,extra=('cairo_lang_runner',))

if __name__=='__main__':build(*(Path(p).resolve() for p in sys.argv[1:]))
