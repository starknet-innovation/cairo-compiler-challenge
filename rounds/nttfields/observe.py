"""Compile the VM event probes against each release binary's dependency graph."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "regions/contracts"))
from link import link

def observe(tree, project, divisions=False):
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / "observe"
        driver = HERE.parent / "nttloops/Trace.rs" if divisions else HERE / "Observe.rs"
        link(tree, exe, driver=driver, extra=("cairo_lang_runner", "cairo_lang_casm"))
        env = dict(os.environ, RUST_MIN_STACK="67108864", RAYON_NUM_THREADS="1")
        return subprocess.check_output([exe, project], cwd=tree, env=env)

if __name__ == "__main__":
    tree, project = (Path(p).resolve() for p in sys.argv[1:3])
    sys.stdout.buffer.write(observe(tree, project, len(sys.argv) == 4))
