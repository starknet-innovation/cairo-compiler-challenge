"""Reconstruct WOTS inputs independently and compare the chain relation to RV64 frames."""
from collections import Counter
from pathlib import Path
from itertools import groupby
import gzip
import hashlib
import json
import struct
import sys

from capture import NAMES
from checked import Call, Pointer, ZERO, relation, require

HERE = Path(__file__).resolve().parent
PINS = (
    ("cee39e9c55749623769f152d1ccf1581125de333ca0a8d437df7d6ff43f2c31e",
     "4b2866c61777bc9e6cf92201dbf58192e7c7231e134ed2a4303c379c2e4f57fc"),
    ("aae421cb2f0f1153a27eba54a25b44f30b5c2336c4ad24eec285402cf84dfe20",
     "c1e39a8b8d3f0162635d17a0c328eaa737309955a2994889d9aedec73fcce6e0"),
    ("9705617247c32f0215e9f60c34d32e498114e97edb09eecd77d76f77080eeffe",
     "6caa3cbd5aba65c278b2fe643d259068879bc6a8146970a39b5642dde3ec145a"),
    ("e967659825b5a29417dd9d86b92f1c43b0706144ec007b674a96846a75f5794b",
     "4276f3c97be86350988f46feb3d79fec74d42ed0e445bea8b057895ed0a4eadb"),
)


def unpack_node(x):
    return tuple(x >> (i*32) & 0xffffffff for i in range(5))


def wire_nodes(sig):
    """Read the 133 chain starts directly, with arbitrary-precision little-endian arithmetic."""
    x = int.from_bytes(sig, "little")
    tail = x >> 20792
    mixed = []
    for radix in (1, 1, 1, 1, 11, 10, 10, 12, 114, 2624, 194, 167, 194, 164, 32, 512, 143,
                  *([135]*168)):
        tail, digit = divmod(tail, radix)
        mixed.append(digit)
    require(len(sig) == 2758 and tail == 0, "wire encoding")
    mids = ((x >> 20664) % 2**128) + (mixed[14] << 128)
    return [unpack_node(((x >> (120*i)) % 2**120) + (((mids >> i) & 1) << 120)
                        + (mixed[16+i] << 121)) for i in range(133)]


def header(block):
    return int.from_bytes(block[:8], "little")


def states(block):
    h = header(block)
    return tuple(unpack_node(int.from_bytes(block[i:i+16], "little")
                             + (((h >> (40+j)) & 1) << 128))
                 for j, i in enumerate((16, 32, 48)))


def key(block):
    h = header(block)
    if h & 255 or (h >> 8) & 15 not in (0, 3):
        return None
    return h % 2**33, block[8:16]


def calls(name, signature, blocks):
    """Return each nonempty call in execution order, with the expected input frames and output."""
    nodes = wire_nodes(signature)
    for identifier, run in groupby(blocks, key):
        if identifier is None:
            continue
        frames = list(run)
        h, address = identifier
        kind, layer, depth = (h >> 8) & 15, (h >> 12) & 15, h >> 28
        start = (header(frames[0]) >> 33) & 127
        end = start + len(frames)
        seed = states(frames[0])[0]
        rows = ()
        mode = 'guard'
        if kind == 0:
            mode = 'single'
            offset = (47, 68, 90, 111)[layer]
            ordinary = 18 + layer % 2
            require(end == (53, 42)[layer % 2], f'{name} WOTS endpoint')
            require(seed == nodes[offset+depth], 'wire starting node')
            if depth >= ordinary:
                mode = 'absorb'
                ends = nodes[offset:offset+ordinary] + [ZERO]
                rows = tuple(ends[i] + ends[i+1] for i in range(0, ordinary, 2))
        else:
            caps = {0: (4, 6, 8, 8), 1: (6, 7, 7, 4), 14: (9, 14, 19)}
            require(end == caps.get(layer, (8, 8, 6))[depth], 'guard endpoint')
            if (layer, depth) == (14, 2):
                require(seed == nodes[0], 'transmitted special node')
        descriptor = (h % 2**32, h >> 32, *struct.unpack("<2I", address), start, end,
                      len(rows), *seed)
        call = Call(descriptor, rows, Pointer(7, 11), Pointer(7, 11+10*len(rows)), Pointer(8, 0))
        # Compare the full 256-bit digest against the node as a single mathematical integer.
        raw = int.from_bytes(hashlib.blake2s(frames[-1]).digest(), "little")
        m = 143 if (kind, layer, depth, end) == (3, 14, 2, 1) else 135
        answer = unpack_node(raw % 2**121 + ((((raw >> 128) % 2**64) % m) << 121))
        if kind == 0:
            nodes[offset+depth] = answer
        yield mode, call, frames, answer


def transcripts(jezero):
    raw = gzip.decompress((HERE / 'oracle.bin.gz').read_bytes())
    stride = 64 * 2262
    require(len(raw) == len(NAMES)*stride, 'archive size')
    for i, name in enumerate(NAMES):
        source = (jezero / f'vectors/shrincs-golf/{name}.json').read_bytes()
        image = raw[i*stride:(i+1)*stride]
        require((hashlib.sha256(source).hexdigest(), hashlib.sha256(image).hexdigest()) == PINS[i],
                'fixture changed')
        vector = json.loads(source)
        blocks = [image[j:j+64] for j in range(0, stride, 64)]
        require(bytes.fromhex(vector['message']) == blocks[0][24:56], 'message binding')
        require(bytes.fromhex(vector['publicKey']) == hashlib.blake2s(blocks[-1]).digest()[:16],
                'root binding')
        yield name, bytes.fromhex(vector['signature']), blocks


def replay(jezero):
    totals = {}
    for name, signature, blocks in transcripts(jezero):
        counts, steps = Counter(), Counter()
        for mode, call, frames, answer in calls(name, signature, blocks):
            proof = relation(call)
            relation(call, proof)
            require(proof.output == answer, 'output')
            require([struct.pack("<16I", *s.frame) for s in proof.steps] == frames,
                    'incorrect BLAKE2s input')
            counts[mode] += 1
            steps[mode] += len(frames)
        require(sum(steps.values()) == 2170 and steps['guard'] == 483, 'compression count')
        totals[name] = dict(chains=dict(counts), steps=dict(steps),
                            other=len(blocks)-sum(steps.values()))
    return totals


if __name__ == '__main__':
    print(json.dumps(replay(Path(sys.argv[1])), indent=2))
