"""Negative and boundary checks on pinned sources and recorded VM traces."""
import gzip
import json
from math import prod
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import check as c

repo = c.HERE.parents[2] / "perseverance"


class NegativeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = c.sources(repo)
        cls.table = c.tables(cls.src)
        cls.streams, cls.paths, cls.edges, _ = c.replay(cls.src, cls.table, "shake")

    def test_mutated_loop(self):
        raw = self.src["engine.cairo"].encode()
        altered = raw.replace(b"bound * q_felt", b"bound * 12288")
        with self.assertRaisesRegex(ValueError, "changed source"):
            c.pinned("engine.cairo", altered, c.sha256(raw).hexdigest())

    def test_altered_root_and_shift(self):
        with self.assertRaisesRegex(ValueError, "twiddle"):
            c.tables(dict(self.src, **{"roots_scaled.cairo":
                                      self.src["roots_scaled.cairo"].replace("[5405]", "[5404]")}))
        with self.assertRaisesRegex(ValueError, "wrong shift"):
            wrong = self.src["falcon512_fast.cairo"].replace(str(c.SHIFT), str(c.SHIFT-c.Q))
            c.fast(wrong, self.table, [0]*512)

    def test_missing_odd(self):
        real = c.layout

        def missing(h, inv):
            for block in real(h, inv):
                yield block[:-1] if h == 4 else block

        with patch.object(c, "layout", missing), self.assertRaisesRegex(ValueError, "coverage"):
            c.loop([c.canonical(1)]*512, self.table, True)

    def test_late_and_early_resets(self):
        for cap in (117, 133):
            with self.assertRaises(ValueError):
                c.loop([c.canonical(1)]*512, self.table, True, cap)

    def test_untrusted_bound(self):
        # intt's input_bits assertion passes. The very first offset is too
        # small for this y, and the true Cairo field value wraps above 2^128.
        w, B = self.table[1][256][0], c.Q**2
        y = B*c.Q//w + 1
        self.assertLessEqual(28+15, 126)
        self.assertGreaterEqual((B*c.Q-w*y) % c.P, 2**128)
        with self.assertRaisesRegex(ValueError, "range failure"):
            c.loop([c.canonical(0), c.Word(y, y, y)] + [c.canonical(0)]*510, self.table, True)

    def test_tight_shift_and_noncanonical_u16(self):
        index = min(range(512), key=lambda i: self.streams["direct"][0][i].low)
        path = self.paths[index]
        coeff = [prod(-w if odd else w for i, (odd, w) in enumerate(path) if j & (1 << i))
                 for j in range(512)]
        poly = [c.Q-1 if a < 0 else 0 for a in coeff]
        outputs, _ = c.fast(self.src["falcon512_fast.cairo"], self.table, poly)
        self.assertEqual(outputs[index].value, 228)
        # Increase each negative input from q-1 to q: u16 still holds, yet
        # the signed result goes negative and felt252_as_u128 truncates.
        bad = [c.Q if a < 0 else 0 for a in coeff]
        wide = (sum(a*x for a, x in zip(coeff, bad)) + c.SHIFT) % c.P
        self.assertGreaterEqual(wide, 2**128)
        with self.assertRaisesRegex(ValueError, "noncanonical"):
            c.fast(self.src["falcon512_fast.cairo"], self.table, bad)

    def test_noncanonical_packing(self):
        for value, slot in [(c.Q**9, 0), (c.Q**8, 28)]:
            words = [0]*29
            words[slot] = value
            with self.assertRaises(ValueError):
                c.oracle.unpack(words)

    def test_lean_rejects_bad_bound(self):
        w, bound, a, b, even, odd = self.edges[0]
        wrong = even[0], even[1] - 1
        with tempfile.TemporaryDirectory(dir=c.HERE) as temp:
            out = Path(temp) / "Bad.lean"
            code = (c.HERE / "Bounds.lean").read_text()
            out.write_text(code + f"example : Bounds.checkSplit {w} {bound} {a} {b} {wrong} {odd} "
                           "= true := by decide +kernel\n")
            result = subprocess.run(["lean", str(out)], cwd=c.HERE, capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("decide", result.stdout)

    def test_honest_remainder_wrong_quotient(self):
        data = json.loads(gzip.decompress((c.HERE.parent / "nttloops/stock.json.gz").read_bytes()))
        row = data["tests"]["probe::full_shake_direct"]["witnesses"][513]
        row[2] = str(int(row[2]) + 1)
        with self.assertRaisesRegex(ValueError, "wrong direct interior witness"):
            c.check_vm(data, "shake", self.streams)


if __name__ == "__main__":
    if len(sys.argv) > 1 and not sys.argv[1].startswith("-"):
        repo = Path(sys.argv.pop(1))
    unittest.main()
