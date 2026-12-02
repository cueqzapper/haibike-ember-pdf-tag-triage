#!/usr/bin/env python3
"""pdf-tag-triage: sort a pile of PDFs by how much accessibility work they need.

Usage: triage.py FILE_OR_FOLDER [...] > report.csv
Needs poppler (pdfinfo, pdftotext). Reads local files only, makes no network calls.

Groups, worst first:
  unreadable  pdfinfo cannot open it, or it needs a password
  scan        (almost) no text layer: needs OCR before tagging
  untagged    text but no structure tags
  no-headings tagged, but no heading tags to navigate by
  check       tags and headings exist: a person still has to check them
"check" is NOT "accessible": wrong reading order, bad tables or useless alt text stay invisible here.
"""
import csv, pathlib, re, subprocess, sys
FIELDS = ["file", "group", "pages", "tagged", "headings", "tables", "figures", "chars_per_page", "title_ok", "title"]
ORDER = ["unreadable", "scan", "untagged", "no-headings", "check"]
SCAN_LIMIT = 100  # visible characters per page

def run(*a):
    try: p = subprocess.run(a, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired: return 1, ""
    return p.returncode, p.stdout.decode("utf-8", "replace")

def title_ok(t):
    """False for empty titles and for names left over from the program or file."""
    return bool(t) and not re.search(r"^(microsoft (word|excel|powerpoint) - |untitled|document\d*$)|\.(docx?|pdf|xlsx?|rtf|wpd)$", t, re.I)

def triage(path):
    path = str(path); row = dict.fromkeys(FIELDS, ""); row["file"] = path
    rc, info = run("pdfinfo", path)
    m = re.search(r"^Pages:\s*(\d+)", info, re.M)
    if rc or not m: row["group"] = "unreadable"; return row
    pages = int(m[1]); tagged = bool(re.search(r"^Tagged:\s*yes", info, re.M))
    t = re.search(r"^Title:[ \t]*(.*)$", info, re.M); title = t[1].strip() if t else ""
    struct = run("pdfinfo", "-struct", path)[1] if tagged else ""
    count = lambda p: len(re.findall(rf"^\s*(?:{p})(?=\s|$)", struct, re.M))
    chars = len(re.sub(r"\s", "", run("pdftotext", path, "-")[1])) // max(pages, 1)
    heads = count("H|H[1-6]")
    group = "scan" if chars < SCAN_LIMIT else "untagged" if not tagged else "no-headings" if not heads else "check"
    row.update(group=group, pages=pages, tagged=int(tagged), headings=heads, tables=count("Table"), figures=count("Figure"),
               chars_per_page=chars, title_ok=int(title_ok(title)), title=title)
    return row

def main(args):
    if not args: print(__doc__, file=sys.stderr); return 2
    files = []
    for a in map(pathlib.Path, args):
        if not a.exists(): print(f"not found: {a}", file=sys.stderr); return 2
        files += sorted(p for p in a.rglob("*") if p.suffix.lower() == ".pdf") if a.is_dir() else [a]
    try: rows = [triage(f) for f in files]
    except FileNotFoundError: print("pdfinfo/pdftotext not found: install poppler", file=sys.stderr); return 2
    rows.sort(key=lambda r: (ORDER.index(r["group"]), -int(r["pages"] or 0)))
    w = csv.DictWriter(sys.stdout, FIELDS); w.writeheader()
    for r in rows:
        # a leading = + - @ would run as a formula in a spreadsheet
        w.writerow({k: "'" + v if isinstance(v, str) and v[:1] in "=+-@" and v else v for k, v in r.items()})
    for g in ORDER:
        s = [r for r in rows if r["group"] == g]
        if s: print(f"{g:12}{len(s):5} files {sum(int(r['pages'] or 0) for r in s):6} pages", file=sys.stderr)
    return 0

if __name__ == "__main__": sys.exit(main(sys.argv[1:]))
