"""Build the observer against the same dependencies used by cairo-test."""
import sys
from pathlib import Path
import tempfile
import json
here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / 'regions/contracts'))
from link import link

def build(tree, out):
    out.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        path = Path(t)/'observe.rs'
        src=(here.parent/'flow/signature.rs').read_text()
        marker='    let config = TestRunConfig'
        assert src.count(marker)==1
        path.write_text(src.replace(marker, (here/'trace.rs').read_text()+'\n'+marker))
        libs=link(tree, out/'observe',driver=path,extra=('cairo_lang_runner',))
        cls=(here.parent/'flow/classes.rs').read_text()
        path.write_text(cls.replace('let casm = CasmContractClass', '''std::fs::write(&args[3], serde_json::to_string_pretty(&class).unwrap()).unwrap();
    let casm = CasmContractClass''').replace('let result = serde_json::json!', '''std::fs::write(&args[4], serde_json::to_string_pretty(&casm).unwrap()).unwrap();
    let result = serde_json::json!'''))
        link(tree, out/'export',driver=path)
    (out/'libs.json').write_text(json.dumps(libs,sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
    build(*(Path(p).resolve() for p in sys.argv[1:]))
