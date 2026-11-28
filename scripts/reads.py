"""Shared model for weekly issue files: loading, validation, de-duplication."""
import datetime as dt
import re
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit

import yaml

CATEGORIES = {
    "explainer": "Explainer",
    "career": "Career & growth",
    "technical": "Technical deep dive",
    "retrospective": "Retrospective",
    "research": "Research",
}
ACCESS = {"free", "partial", "paywalled"}
REQUIRED = ("id", "title", "url", "author", "publication", "year",
            "category", "reading_minutes", "summary", "access")
OPTIONAL = ("caveat", "note")
TEXT = ("title", "author", "publication", "summary", "caveat", "note")
ID_RE = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
PATH_RE = re.compile(r"issues/(\d{4})/(\d{4}-\d{2}-\d{2})\.yaml")
TRACKING = re.compile(r"(utm_.*|fbclid|gclid|ref|ref_src|mc_cid|mc_eid)")


class Invalid(Exception):
    pass


class _UniqueLoader(yaml.SafeLoader):
    """SafeLoader that rejects repeated mapping keys."""


def _mapping(loader, node):
    keys = [loader.construct_object(k) for k, _ in node.value]
    if len(keys) != len(set(map(str, keys))):
        raise Invalid("duplicate key in YAML")
    return loader.construct_mapping(node, deep=True)


_UniqueLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def normalize_url(url):
    """Comparison key for a link. Never used as the link itself."""
    p = urlsplit(url.strip())
    host = (p.hostname or "").removeprefix("www.")
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True)
                             if not TRACKING.fullmatch(k)))
    return host + p.path.rstrip("/") + ("?" + query if query else "")


def work_key(pick):
    squash = lambda s: re.sub(r"[\W_]+", "", s.casefold())
    return squash(pick["title"]), squash(pick["author"])


def parse(text):
    try:
        return yaml.load(text, Loader=_UniqueLoader)
    except yaml.YAMLError as e:
        raise Invalid(f"bad YAML: {e}") from e


def validate(data, date):
    """Return a list of problems with one issue; empty means valid."""
    if not isinstance(data, dict) or set(data) != {"date", "picks"}:
        return ["top level must contain exactly 'date' and 'picks'"]
    errors = []
    try:
        dt.date.fromisoformat(date)
    except ValueError:
        errors.append(f"bad date in filename: {date}")
    if str(data["date"]) != date:
        errors.append(f"date {data['date']} does not match filename {date}")
    picks = data["picks"]
    if not isinstance(picks, list) or not 1 <= len(picks) <= 10:
        return errors + ["picks must be a list of 1 to 10 entries"]
    for n, p in enumerate(picks, 1):
        if not isinstance(p, dict):
            errors.append(f"pick {n}: not a mapping")
            continue
        where = f"pick {n}"
        missing = [k for k in REQUIRED if p.get(k) in (None, "")]
        unknown = [str(k) for k in p if k not in REQUIRED + OPTIONAL]
        if missing:
            errors.append(f"{where}: missing {', '.join(missing)}")
        if unknown:
            errors.append(f"{where}: unknown fields {', '.join(unknown)}")
        if missing:
            continue
        for k in TEXT:
            v = p.get(k)
            if v is None:
                continue
            if not isinstance(v, str) or not v.isprintable() or len(v) > 700:
                errors.append(f"{where}: {k} must be one line of text, at most 700 characters")
            elif "<!--" in v or "-->" in v:
                errors.append(f"{where}: {k} must not contain HTML comment markers")
        if not isinstance(p["id"], str) or not ID_RE.fullmatch(p["id"]):
            errors.append(f"{where}: id must be a lowercase slug")
        url = p["url"]
        try:
            u = urlsplit(url)
            ok = (u.scheme in ("http", "https") and u.hostname and not u.username
                  and not re.search(r"[\s<>()\"'`\\]", url))
        except (ValueError, TypeError, AttributeError):
            ok = False
        if not ok:
            errors.append(f"{where}: url must be a plain http(s) link")
        if p["category"] not in list(CATEGORIES):
            errors.append(f"{where}: category must be one of {', '.join(CATEGORIES)}")
        if p["access"] not in sorted(ACCESS):
            errors.append(f"{where}: access must be one of {', '.join(sorted(ACCESS))}")
        for k, lo, hi in (("year", 1500, 2200), ("reading_minutes", 1, 600)):
            if type(p[k]) is not int or not lo <= p[k] <= hi:
                errors.append(f"{where}: {k} must be an integer from {lo} to {hi}")
    if errors:
        return errors
    ids = [p["id"] for p in picks]
    if len(ids) != len(set(ids)):
        errors.append("pick ids must be unique within an issue")
    return errors + duplicates(picks, [])


def duplicates(picks, earlier):
    """Picks that repeat each other or any of the (date, pick) pairs in earlier."""
    urls, works, errors = {}, {}, []
    for date, p in earlier:
        urls[normalize_url(p["url"])] = date
        works[work_key(p)] = date
    for p in picks:
        u, w = normalize_url(p["url"]), work_key(p)
        seen = urls.get(u) or works.get(w)
        if seen:
            errors.append(f"duplicate: {p['id']} already appears in {seen}")
        urls[u] = works[w] = "this issue"
    return errors


def load_file(path):
    path = Path(path)
    data = parse(path.read_text(encoding="utf-8"))
    errors = validate(data, path.stem)
    if errors:
        raise Invalid("\n".join(f"{path}: {e}" for e in errors))
    return data


def load_tree(root):
    """All issues under root/YYYY/DATE.yaml, oldest first, checked against each other."""
    issues, earlier = [], []
    for path in sorted(Path(root).rglob("*.yaml"), key=lambda p: p.stem):
        if path.parent.name != path.stem[:4]:
            raise Invalid(f"{path}: must be in the {path.stem[:4]}/ folder")
        data = load_file(path)
        errors = duplicates(data["picks"], earlier)
        if errors:
            raise Invalid("\n".join(f"{path}: {e}" for e in errors))
        earlier += [(path.stem, p) for p in data["picks"]]
        issues.append({"date": path.stem, "picks": data["picks"]})
    return issues
