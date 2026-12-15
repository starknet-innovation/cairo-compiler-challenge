"""Replay a pinned VM trace from a fresh Falcon project and built compiler."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'regions/contracts'))
from link import link


def run(role, tree, project, out):
    folder = 'integrated' if role == 'integrated' else 'ntt'
    arm = 'A' if role == 'stock' else 'B'
    capture = HERE.parent / 'falcon512' / folder / 'capture.json'
    recorded = json.loads(capture.read_text())
    pins = json.loads((HERE / 'receipt.json').read_text())[role]
    tree_id = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], cwd=tree, text=True).strip()
    tool = recorded['tools'][arm]
    if tree_id != tool['tree'] or tool['commit'] != pins['commit']:
        raise ValueError('unexpected compiler tree')
    if subprocess.check_output(['git', 'status', '--porcelain'], cwd=tree):
        raise ValueError('compiler worktree is dirty')
    if project.name != 'test':
        raise ValueError('expected generated test project')
    inputs = {p.relative_to(project.parent).as_posix(): sha256(p.read_bytes()).hexdigest()
              for p in project.parent.rglob('*') if p.is_file()}
    if inputs != recorded['inputs']:
        raise ValueError('Falcon project differs from the measured inputs')
    out.mkdir(exist_ok=False)
    exe = out / 'driver'
    link(tree, exe, driver=HERE / 'Trace.rs', extra=('cairo_lang_runner', 'cairo_lang_casm'))
    trace = out / 'trace.json'
    env = dict(os.environ, RUST_MIN_STACK='67108864', RAYON_NUM_THREADS='1')
    with trace.open('xb') as f:
        subprocess.run([exe, project], cwd=tree, env=env, stdout=f, check=True)
    actual = sha256(trace.read_bytes()).hexdigest()
    if actual != pins['trace_sha256']:
        raise ValueError(f'unexpected trace digest {actual}')
    print(role, actual)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('role', choices=('stock', 'integrated', 'ntt'))
    for name in ('tree', 'project', 'out'):
        parser.add_argument(name, type=lambda s: Path(s).resolve())
    run(**vars(parser.parse_args()))
