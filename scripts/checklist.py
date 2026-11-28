#!/usr/bin/env python3
"""Render a weekly PR description, and read ticks back from it.

  checklist.py issues/YYYY/DATE.yaml > body.md
"""
import re
import sys

import reads

ITEM = re.compile(r"- \[([ xX])\] .*<!-- pick:([a-z0-9-]+) -->[ \t]*")
HEADER = """Tick the picks you want, then comment `/publish` on this PR.

- Unticked picks are removed, and the rest are merged and published.
- To reject the whole week, close this PR.
- Do not use the merge button: it publishes **every** pick, ticked or not.
"""


def escape(text):
    """Make untrusted text inert in GitHub Markdown, including @mentions and #refs."""
    text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    text = re.sub(r"([\\`*_\[\]~|])", r"\\\1", text)
    text = re.sub(r"([@#])(?=\w)", "\\1\u200b", text)
    return text.replace("://", ":\u200b//")


def render(data):
    out = [HEADER]
    for p in data["picks"]:
        access = "" if p["access"] == "free" else f" · {p['access']}"
        out.append(f"- [ ] **{escape(p['title'])}** · {reads.CATEGORIES[p['category']]}"
                   f" · {p['reading_minutes']} min{access} <!-- pick:{p['id']} -->")
        out.append(f"  [Read the article]({p['url']}) · {escape(p['author'])}, "
                   f"{escape(p['publication'])}, {p['year']}\n")
        out.append(f"  {escape(p['summary'])}")
        if p.get("caveat"):
            out.append(f"\n  *Caveat:* {escape(p['caveat'])}")
        out.append("")
    return "\n".join(out)


def parse_ticks(body):
    """Map of pick id -> ticked. Raises on a repeated or malformed marker."""
    ticks = {}
    for line in (body or "").splitlines():
        m = ITEM.fullmatch(line)
        if not m:
            if "<!-- pick:" in line:
                raise reads.Invalid("a checklist line was altered: " + line[:80])
            continue
        if m[2] in ticks:
            raise reads.Invalid(f"pick {m[2]} is listed twice")
        ticks[m[2]] = m[1] != " "
    return ticks


if __name__ == "__main__":
    print(render(reads.load_file(sys.argv[1])))
