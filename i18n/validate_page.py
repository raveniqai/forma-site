#!/usr/bin/env python3
"""Checks translated guide pages against their English originals.  Usage: validate_page.py <lang> <section/file.md> [...]
Same front-matter keys and order value; same image files; same link targets (the URL part); same number of headings, list items and table rows."""
import re, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
def parts(t):
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", t, re.S)
    if not m: return None, t
    fm = {k.strip(): v.strip() for k, _, v in (l.partition(":") for l in m.group(1).splitlines())}
    return fm, m.group(2)
def shape(b):
    return {
        "images": sorted(re.findall(r"!\[[^\]]*\]\(([^)\s]+)\)", b)),
        "links": sorted(re.findall(r"(?<!!)\[[^\]]+\]\(([^)\s]+)\)", b)),
        "headings": len(re.findall(r"^#{1,6} ", b, re.M)),
        "bullets": len(re.findall(r"^\s*[-*] ", b, re.M)),
        "numbered": len(re.findall(r"^\s*\d+\. ", b, re.M)),
        "rows": len(re.findall(r"^\|", b, re.M)),
        "quotes": len(re.findall(r"^>", b, re.M)),
    }
def main(lang, files):
    bad = 0
    for f in files:
        en, tr = ROOT / "content" / "guide" / f, ROOT / "i18n" / lang / "guide" / f
        if not tr.exists(): print("MISSING", f); bad += 1; continue
        fe, be = parts(en.read_text(encoding="utf-8")); ft, bt = parts(tr.read_text(encoding="utf-8"))
        if ft is None: print("NO FRONT MATTER", f); bad += 1; continue
        for k in ("title", "summary", "order"):
            if not ft.get(k): print("FRONT MATTER lacks", k, f); bad += 1
        if ft.get("order") != fe.get("order"): print("ORDER changed", f); bad += 1
        se, st = shape(be), shape(bt)
        for k in se:
            if se[k] != st[k]: print("MISMATCH", k, f, se[k] if not isinstance(se[k], list) else len(se[k]), "->", st[k] if not isinstance(st[k], list) else len(st[k])); bad += 1
        if re.search(r"\b(TODO|VERIFY)\b", bt): print("MARKER", f); bad += 1
    print("OK" if not bad else f"{bad} problems"); return 1 if bad else 0
sys.exit(main(sys.argv[1], sys.argv[2:]))
