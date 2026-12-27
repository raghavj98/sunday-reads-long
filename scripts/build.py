#!/usr/bin/env python3
"""Build the static site from issues/ into _site/."""
import argparse
import datetime as dt
import itertools
import shutil
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

import reads

ROOT = Path(__file__).resolve().parent.parent


def pretty(date):
    d = dt.date.fromisoformat(date)
    return f"{d.day} {d:%B %Y}"


def short(date):
    d = dt.date.fromisoformat(date)
    return f"{d.day} {d:%b}"


def by_month(issues):
    """[("December 2026", [date, ...]), ...] in the order the issues are given."""
    month = lambda date: f"{dt.date.fromisoformat(date):%B %Y}"
    return [(m, list(dates)) for m, dates in
            itertools.groupby((i["date"] for i in issues), key=month)]


def build(issues_dir, out, site_url):
    issues = reads.load_tree(issues_dir)[::-1]
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    env = Environment(loader=FileSystemLoader(ROOT / "site/templates"),
                      autoescape=True, undefined=StrictUndefined)
    env.filters["pretty"] = pretty
    env.filters["short"] = short
    common = {"categories": reads.CATEGORIES, "site_url": site_url.rstrip("/"),
              "months": by_month(issues)}

    def page(template, target, **ctx):
        target = out / target
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(env.get_template(template).render(**common, **ctx), encoding="utf-8")

    page("index.html", "index.html", issues=issues, current=None, root="")
    for issue in issues:
        page("issue.html", f"issues/{issue['date']}/index.html", issue=issue,
             current=issue["date"], root="../../")
    page("feed.xml", "feed.xml", issues=issues[:20])
    shutil.copytree(ROOT / "site/static", out / "static")
    return len(issues)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", default=str(ROOT / "issues"))
    ap.add_argument("--out", default=str(ROOT / "_site"))
    ap.add_argument("--site-url", default="https://raghavj98.github.io/sunday-reads-long")
    a = ap.parse_args()
    print(f"Built {build(a.issues, a.out, a.site_url)} issue(s) into {a.out}")
