"""Link the VM observation probe with cairo-test's own release dependencies."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "regions/contracts"))
from link import link


def observe(tree, project):
    with tempfile.TemporaryDirectory() as work:
        exe = Path(work) / "observe"
        link(tree, exe, driver=HERE / "Observe.rs", extra=("cairo_lang_runner",))
        env = dict(os.environ, RUST_MIN_STACK="67108864", RAYON_NUM_THREADS="1")
        return subprocess.check_output([exe, project], cwd=tree, env=env)


if __name__ == "__main__":
    tree, project = (Path(p).resolve() for p in sys.argv[1:])
    sys.stdout.buffer.write(observe(tree, project))
