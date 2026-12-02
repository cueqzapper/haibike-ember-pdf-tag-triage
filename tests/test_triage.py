"""Run: python3 -m unittest discover -s tests   (needs poppler)"""
import csv, io, pathlib, subprocess, sys, tempfile, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from triage import title_ok, triage
TEXT = "The board met at seven and approved the minutes of the previous meeting without any change at all. " * 2

def pdf(path, text=TEXT, tags=(), title=""):
    """Write a one-page PDF; tags = structure types, one marked block each."""
    lines = [text[i:i + 70] for i in range(0, len(text), 70)]
    body = "BT /F1 10 Tf 12 TL 50 750 Td " + " ".join(f"({l}) Tj T*" for l in lines) + " ET"
    if tags: body = "".join(f"/{t} <</MCID {i}>> BDC {body if i == 0 else ''} EMC\n" for i, t in enumerate(tags))
    o = {1: "<</Type/Catalog/Pages 2 0 R" + ("/MarkInfo<</Marked true>>/StructTreeRoot 6 0 R" if tags else "") + ">>",
         2: "<</Type/Pages/Kids[3 0 R]/Count 1>>",
         3: "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/StructParents 0/Resources<</Font<</F1 5 0 R>>>>>>",
         4: f"<</Length {len(body)}>>\nstream\n{body}\nendstream", 5: "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
         7: f"<</Title({title})>>"}
    kids = list(range(8, 8 + len(tags)))
    o[6] = "<</Type/StructTreeRoot/K[" + " ".join(f"{k} 0 R" for k in kids) + "]/ParentTree<</Nums[0[" + " ".join(f"{k} 0 R" for k in kids) + "]]>>>>"
    for i, (k, t) in enumerate(zip(kids, tags)): o[k] = f"<</Type/StructElem/S/{t}/P 6 0 R/Pg 3 0 R/K {i}>>"
    out, pos = b"%PDF-1.7\n", {}
    for n in sorted(o): pos[n] = len(out); out += f"{n} 0 obj\n{o[n]}\nendobj\n".encode("latin-1")
    x = len(out); out += f"xref\n0 {len(o) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{pos[n]:010} 00000 n \n".encode() for n in sorted(o))
    out += f"trailer<</Size {len(o) + 1}/Root 1 0 R/Info 7 0 R>>\nstartxref\n{x}\n%%EOF".encode(); pathlib.Path(path).write_bytes(out)

class T(unittest.TestCase):
    def setUp(self): self.t = tempfile.TemporaryDirectory(); self.d = pathlib.Path(self.t.name)
    def tearDown(self): self.t.cleanup()
    def test_groups(self):
        for name, kw, want in [("scan", dict(text=""), "scan"), ("plain", {}, "untagged"), ("p", dict(tags=["P"]), "no-headings"),
                               ("h", dict(tags=["H1", "P", "Table", "Figure"]), "check")]:
            f = self.d / (name + ".pdf"); pdf(f, **kw); r = triage(f)
            with self.subTest(name): self.assertEqual(r["group"], want)
        self.assertEqual((r["headings"], r["tables"], r["figures"], r["pages"]), (1, 1, 1, 1))
    def test_unreadable(self):
        f = self.d / "x.pdf"; f.write_text("no pdf"); self.assertEqual(triage(f)["group"], "unreadable")
    def test_titles(self):
        for t in ("", "Microsoft Word - minutes.docx", "agenda.pdf", "Untitled", "Document1"): self.assertFalse(title_ok(t), t)
        self.assertTrue(title_ok("Town Board Minutes, 6 May 2026"))
    def test_cli(self):
        pdf(self.d / "a.pdf", tags=["H1"], title="=1+1"); pdf(self.d / "b.PDF")
        p = subprocess.run([sys.executable, str(ROOT / "triage.py"), str(self.d)], capture_output=True, text=True)
        rows = list(csv.DictReader(io.StringIO(p.stdout)))
        self.assertEqual([r["group"] for r in rows], ["untagged", "check"]); self.assertEqual(rows[1]["title"], "'=1+1")
        self.assertEqual(subprocess.run([sys.executable, str(ROOT / "triage.py"), "/does/not/exist"], capture_output=True).returncode, 2)

if __name__ == "__main__": unittest.main()
