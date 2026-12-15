"""Receipt regressions and independent oracle tests."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from oracle import Q, N, unpack, evaluate
from review import HERE, review
from differential import inverse


class Review(unittest.TestCase):
    def test_forward_and_inverse(self):
        for coeffs in ([0]*(N-1)+[1], [Q-1]*N, [i**3 % Q for i in range(N)]):
            self.assertEqual(inverse(list(evaluate(coeffs))), coeffs)

    def test_noncanonical(self):
        canonical = [0]*29
        self.assertEqual(unpack(canonical), [0]*N)
        for pos, value in ((0,Q**9), (0,(Q**9)<<128), (28,Q**8)):
            altered = canonical.copy()
            altered[pos] = value
            with self.assertRaises(ValueError):
                unpack(altered)

    def test_receipts(self):
        upstream, current = review(HERE/"integrated"), review(HERE/"ntt")
        self.assertEqual(upstream["A"],current["A"])
        saved = 0
        for name, row in current["B"].items():
            old = upstream["B"][name]
            delta = tuple(old[k]-row[k] for k in ("steps", "gas", "holes"))
            rc = old["builtins"].get("range_check_builtin",0)-row["builtins"].get("range_check_builtin",0)
            if delta[0]:
                self.assertIn("_direct", name)
                self.assertEqual((*delta,rc), (5188, 641680, 0, 1024))
                saved += 1
            else:
                self.assertEqual(old, row)
        self.assertEqual(saved,10)

    def test_omitted_or_corrupt(self):
        with TemporaryDirectory() as temp:
            out = Path(temp)/"ntt"
            out.mkdir()
            source = HERE/"ntt"
            records = {file.name:json.loads(file.read_text()) for file in source.glob("*.json")}
            for file, path, value in (
                ("capture.json", ["runs","one",2,"arm"], "A"),
                ("capture.json", ["runs","two",0,"sha256"], "0"*64),
                ("capture.json", ["inputs","probe/lib.cairo"], "0"*64),
                ("capture.json", ["tools","B","commit"], "0"*40),
                ("classes.json", ["B","shake_direct","selectors"], {}),
                ("differential.json", ["runs",0,"log"], ""),
            ):
                for key, obj in records.items():
                    (out/key).write_text(json.dumps(obj))
                doc=json.loads((out/file).read_text())
                row=doc
                for step in path[:-1]:
                    row=row[step]
                row[path[-1]]=value
                (out/file).write_text(json.dumps(doc))
                with self.assertRaises(ValueError):
                    review(out)


if __name__ == "__main__":
    unittest.main()
