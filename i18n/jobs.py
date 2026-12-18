#!/usr/bin/env python3
"""Prints the spec for one translation job.  Usage: jobs.py chrome <lang> | guide <lang> <group>"""
import json, sys, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
NAMES = {"es": "Spanish", "fr": "French", "tr": "Turkish", "ar": "Arabic (Modern Standard, written right to left)"}
def groups():
    out = {}
    secs = [s["id"] for s in json.loads((ROOT / "content/guide/sections.json").read_text())]
    for s in secs:
        fs = sorted(p.name for p in (ROOT / "content/guide" / s).glob("*.md"))
        if s == "train":
            out["train1"], out["train2"] = [f"train/{f}" for f in fs[:6]], [f"train/{f}" for f in fs[6:]]
        else:
            out[s] = [f"{s}/{f}" for f in fs]
    out["power-help"] = out.pop("power") + out.pop("help")
    return out
COMMON = """Read i18n/GLOSSARY.md first and follow it exactly (tone, kept words, the term table). The site is for Forma 360, a friendly, honest fitness and nutrition coach app for iPhone.
Never add, drop or change facts, numbers, steps, warnings or links. Translate naturally for a native reader, not word for word. Do not add medical claims. Keep markdown structure, brand and product names, and units unchanged.
Do not touch any file other than the ones named. Do not run build.py."""
def main():
    kind, lang = sys.argv[1], sys.argv[2]
    n = NAMES[lang]
    if kind == "chrome":
        print(f"""Translate the website chrome of Forma into {n}.
1. Read i18n/en/ui.json. Write i18n/{lang}/ui.json: the same keys (exactly), values translated. Keep {{app}}, {{short}}, {{email}}, {{root}} slots and the HTML in guide_home_lead unchanged (translate only the visible words).
2. For each of templates/index.html, templates/tutorials.html, templates/support.html, templates/404.html write i18n/{lang}/templates/<same name>: translate every visible text, the alt text of images, figcaption and aria-label values; keep every tag, attribute, URL, image file name, id, class and every {{{{token}}}} exactly. Keep anchors (#backup etc.) as ids unchanged.
{COMMON}
Check: python3 -c "import json;a=json.load(open('i18n/en/ui.json'));b=json.load(open('i18n/{lang}/ui.json'));assert set(a)==set(b)" must pass; and every {{{{token}}}} in each English template must appear the same number of times in your template.""")
    else:
        files = groups()[sys.argv[3]]
        extra = ""
        if sys.argv[3] == "start":
            extra = f"Also write i18n/{lang}/guide/sections.json: translate the title and blurb of every section in content/guide/sections.json, keep ids and order.\n"
        print(f"""Translate these website guide pages into {n}: {', '.join(files)} (under content/guide/).
For each, write i18n/{lang}/guide/<same section>/<same file name>.md. Keep the front matter keys (title, summary, order) with the SAME order number; translate title and summary. Keep images ![alt](file.png) file names and translate the alt text. Keep link URLs (like /guide/train/x/) unchanged and translate the link text. Keep headings, list structure and tables.
{extra}{COMMON}
Check: python3 i18n/validate_page.py {lang} {' '.join(files)} must print OK. Fix every reported problem until it does.""")
main()
