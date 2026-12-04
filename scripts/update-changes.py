#!/usr/bin/env python3
"""Regenerate the <Changes> section of ryansend.xml from ryansend's GitHub releases.

Community Applications shows <Changes> as the app's Change Log. Run this after
promoting a release to latest, so the log matches what :latest users get:

    scripts/update-changes.py --through v1.12.3

Without --through it uses the newest GitHub release that is not a pre-release.
Needs the gh CLI, logged in. Releases start at v1.12.0, whose notes cover
everything merged before it.
"""

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

REPO = "rlittlefield/ryansend"
TEMPLATE = Path(__file__).resolve().parent.parent / "ryansend.xml"
VERSION_TAG = re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")


def version_key(tag):
    return tuple(map(int, VERSION_TAG.match(tag).groups()))


def releases():
    found, page = {}, 1
    while True:
        out = subprocess.run(
            ["gh", "api", f"repos/{REPO}/releases?per_page=100&page={page}"],
            check=True, capture_output=True, text=True,
        ).stdout
        data = json.loads(out)
        found.update({r["tag_name"]: r for r in data if not r["draft"] and VERSION_TAG.match(r["tag_name"])})
        if len(data) < 100:
            return found
        page += 1


def release_items(body):
    items = []
    for line in body.splitlines():
        m = re.match(r"^\s*[*-]\s+(.*)$", line)
        if not m or "made their first contribution" in m.group(1):
            continue
        # "Title by @user in https://github.com/.../pull/18" -> "Title (#18)"
        items.append(re.sub(r" by @[\w-]+ in https://github\.com/\S+/pull/(\d+)$", r" (#\1)", m.group(1)))
    return items or ["Maintenance release"]


def build_changes(rels, through, count):
    tags = sorted((t for t in rels if version_key(t) <= version_key(through)), key=version_key, reverse=True)
    sections = []
    for tag in tags[:count]:
        rel = rels[tag]
        items = release_items(rel.get("body") or "")
        sections.append(f"### {tag[1:]} ({rel['published_at'][:10]})\n" + "\n".join(f"- {t}" for t in items))
    sections.append(f"Full release notes: https://github.com/{REPO}/releases")
    return "\n\n".join(sections)


def write_template(changes):
    xml = TEMPLATE.read_text()
    block = f"<Changes>\n{escape(changes)}\n  </Changes>"
    if re.search(r"<Changes>.*?</Changes>", xml, re.S):
        xml = re.sub(r"<Changes>.*?</Changes>", lambda _: block, xml, count=1, flags=re.S)
    else:
        xml = xml.replace("</Overview>", "</Overview>\n  " + block, 1)
    TEMPLATE.write_text(xml)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--through", help="newest version to include, such as v1.12.3")
    p.add_argument("--count", type=int, default=10, help="how many versions to list (default 10)")
    p.add_argument("--print", action="store_true", help="print the changes instead of writing ryansend.xml")
    args = p.parse_args()

    rels = releases()
    through = args.through
    if through is None:
        stable = [t for t, r in rels.items() if not r["prerelease"]]
        if not stable:
            sys.exit("no non-prerelease release found, pass --through")
        through = max(stable, key=version_key)
    elif through not in rels:
        sys.exit(f"{through} has no GitHub release in {REPO}")

    changes = build_changes(rels, through, args.count)
    if args.print:
        print(changes)
    else:
        write_template(changes)
        print(f"Updated {TEMPLATE.name} through {through}")


if __name__ == "__main__":
    main()
