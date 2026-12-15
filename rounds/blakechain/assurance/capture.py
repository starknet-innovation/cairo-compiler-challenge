"""Capture every HASH input from the pinned Jezero RV64 verification images."""
from pathlib import Path
import hashlib
import json
import sys
import argparse
import gzip
import subprocess
from dataclasses import asdict


NAMES = ("blake2s", "blake2s-message-1", "blake2s-message-5", "blake2s-message-8")
JEZERO = "43eb5c4cdb424fe5ca18fadb52fbabe0d2b13aeb"


def capture(jezero, image_dir):
    for path in ("bench/shrincs-golf/replay_vectors.py", "bench/shrincs-golf/export_images.py",
                 "vectors/shrincs-golf/images.json", *(f"vectors/shrincs-golf/{n}.json" for n in NAMES)):
        expected = subprocess.check_output(["git", "-C", jezero, "show", f"{JEZERO}:{path}"])
        if (jezero / path).read_bytes() != expected:
            raise ValueError(f"unexpected Jezero source {path}")
    sys.path.insert(0, str(jezero / "bench/shrincs-golf"))
    import replay_vectors as rv
    fixtures = jezero / "vectors/shrincs-golf"
    if (fixtures / "images.json").read_bytes() != (image_dir / "images.json").read_bytes():
        raise ValueError("image manifest changed")
    images = rv.read_images(image_dir)
    for name in NAMES:
        fixture = json.loads((fixtures / f"{name}.json").read_text())
        frames = []

        def oracle(msg):
            if len(msg) != 64:
                raise ValueError("unexpected input size")
            frames.append(bytes(msg))
            return hashlib.blake2s(msg)

        inputs = [(rv.PK_OFFSET, bytes.fromhex(fixture["publicKey"])),
                  (rv.MESSAGE_OFFSET, bytes.fromhex(fixture["message"])),
                  (rv.SIGNATURE_OFFSET, bytes.fromhex(fixture["signature"]))]
        receipt, _, lengths = rv.run(images, "verify", inputs, hash_input=oracle)
        if asdict(receipt) != fixture["verify"] or receipt.exit_code != 0 or lengths != {64: 2262}:
            raise ValueError(f"unexpected oracle result for {name}")
        yield name, frames


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jezero", type=Path)
    parser.add_argument("images", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("xb") as target, gzip.GzipFile(
        filename="", mode="wb", fileobj=target, mtime=0
    ) as output:
        for name, frames in capture(args.jezero, args.images):
            transcript = b"".join(frames)
            output.write(transcript)
            print(name, len(frames), hashlib.sha256(transcript).hexdigest())
