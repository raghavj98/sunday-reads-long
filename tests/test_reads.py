import base64
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build, checklist, publish, reads  # noqa: E402

DATE = "2030-01-06"
PATH = f"issues/2030/{DATE}.yaml"


def pick(n, **kw):
    return {"id": f"p{n}", "title": f"Title {n}", "url": f"https://example.com/{n}",
            "author": "A. Writer", "publication": "Example", "year": 2020,
            "category": "technical", "reading_minutes": 10, "summary": "Summary.",
            "access": "free", **kw}


def issue(*picks):
    return {"date": DATE, "picks": list(picks or [pick(1), pick(2), pick(3)])}


def ticked(data, *ids):
    body = checklist.render(data)
    for i in ids:
        body = "\n".join(l.replace("- [ ]", "- [x]") if l.endswith(f"pick:{i} -->") else l
                         for l in body.split("\n"))
    return body


class FakeApi:
    def __init__(self, data, body, **pr):
        self.data, self.writes = data, []
        self.pr = {"state": "open", "draft": False, "body": body, "base": {"ref": "main"},
                   "head": {"ref": f"picks/{DATE}", "sha": "s1", "repo": {"full_name": "o/r"}}, **pr}
        self.files = [{"filename": PATH, "status": "added"}]

    def __call__(self, method, path, payload=None):
        if method != "GET":
            self.writes.append((method, path, payload))
            return {"commit": {"sha": "s2"}}
        if "/files" in path:
            return self.files
        if "/contents/" in path:
            raw = yaml.safe_dump(self.data).encode()
            return {"content": base64.b64encode(raw).decode(), "sha": "blob"}
        return self.pr


class Validation(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(reads.validate(issue(), DATE), [])

    def test_rejects_bad_fields(self):
        for bad in ({"url": "javascript:alert(1)"}, {"url": "https://a.com/x)y"},
                    {"year": "2020"}, {"category": "news"}, {"category": []},
                    {"title": "a\nb"}, {"summary": "x <!-- pick:p9 -->"},
                    {"extra": 1}, {"title": ""}, {"id": "A B"}):
            with self.subTest(bad=bad):
                self.assertTrue(reads.validate(issue(pick(1, **bad)), DATE))

    def test_duplicates_by_url_and_work(self):
        earlier = [("2029-12-30", pick(1))]
        same_url = pick(9, url="http://www.example.com/1/?utm_source=x#top")
        same_work = pick(8, title="title  1!", url="https://mirror.org/a")
        self.assertEqual(len(reads.duplicates([same_url], earlier)), 1)
        self.assertEqual(len(reads.duplicates([same_work], earlier)), 1)
        self.assertEqual(reads.duplicates([pick(2)], earlier), [])

    def test_duplicate_yaml_key(self):
        with self.assertRaises(reads.Invalid):
            reads.parse("a: 1\na: 2\n")


class Checklist(unittest.TestCase):
    def test_roundtrip(self):
        self.assertEqual(checklist.parse_ticks(ticked(issue(), "p2")),
                         {"p1": False, "p2": True, "p3": False})

    def test_mentions_and_markdown_are_inert(self):
        body = checklist.render(issue(pick(1, summary="@someone see #12 [x](https://evil.test)")))
        for live in ("@someone", "#12", "[x](", "https://evil.test"):
            self.assertNotIn(live, body)

    def test_altered_or_repeated_marker(self):
        for body in ("text <!-- pick:p1 -->", ticked(issue()) + "\n- [x] a <!-- pick:p1 -->"):
            with self.assertRaises(reads.Invalid):
                checklist.parse_ticks(body)


class Publishing(unittest.TestCase):
    def run_publish(self, api):
        with tempfile.TemporaryDirectory() as d:
            return publish.publish("o/r", 1, api=api, issues_dir=d, sleep=lambda s: None)

    def test_keeps_only_ticked(self):
        api = FakeApi(issue(), ticked(issue(), "p1", "p3"))
        self.assertEqual(self.run_publish(api), (2, 3))
        (_, _, update), (_, _, merge) = api.writes
        kept = yaml.safe_load(base64.b64decode(update["content"]))
        self.assertEqual([p["id"] for p in kept["picks"]], ["p1", "p3"])
        self.assertEqual(merge["sha"], "s2")

    def test_all_ticked_merges_without_commit(self):
        api = FakeApi(issue(), ticked(issue(), "p1", "p2", "p3"))
        self.run_publish(api)
        self.assertEqual([w[2]["sha"] for w in api.writes], ["s1"])

    def test_retry_after_partial_run(self):
        api = FakeApi(issue(pick(1)), ticked(issue(), "p1"))
        self.assertEqual(self.run_publish(api), (1, 1))

    def assert_refused(self, api):
        with self.assertRaises(reads.Invalid):
            self.run_publish(api)
        self.assertEqual(api.writes, [])

    def test_refusals(self):
        body = ticked(issue(), "p1")
        self.assert_refused(FakeApi(issue(), ticked(issue())))
        self.assert_refused(FakeApi(issue(), ticked(issue(pick(1), pick(2)), "p1")))
        self.assert_refused(FakeApi(issue(pick(2)), body))
        self.assert_refused(FakeApi(issue(), body, state="closed"))
        self.assert_refused(FakeApi(issue(), body, base={"ref": "archive"}))
        self.assert_refused(FakeApi(issue(), body, head={
            "ref": f"picks/{DATE}", "sha": "s1", "repo": {"full_name": "evil/r"}}))
        extra = FakeApi(issue(), body)
        extra.files.append({"filename": "scripts/publish.py", "status": "modified"})
        self.assert_refused(extra)


class Build(unittest.TestCase):
    def test_build_escapes_html(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "issues/2030").mkdir(parents=True)
            (root / PATH).write_text(yaml.safe_dump(issue(pick(1, title="<script>x</script>"))))
            self.assertEqual(build.build(root / "issues", root / "out", "https://e.test"), 1)
            for name in ("index.html", "feed.xml"):
                self.assertNotIn("<script>x", (root / "out" / name).read_text())

    def test_sidebar_groups_dates_by_month(self):
        dates = ["2030-02-03", "2030-01-27", "2030-01-20", "2029-01-07"]
        self.assertEqual(build.by_month([{"date": d} for d in dates]),
                         [("February 2030", dates[:1]), ("January 2030", dates[1:3]),
                          ("January 2029", dates[3:])])

    def test_empty_site(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(build.build(Path(d) / "none", Path(d) / "out", "https://e.test"), 0)


if __name__ == "__main__":
    unittest.main()
