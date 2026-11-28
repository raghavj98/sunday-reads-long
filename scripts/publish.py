#!/usr/bin/env python3
"""Apply the PR checklist: drop unticked picks, then squash-merge.

Runs from a trusted checkout of main. Everything read from the PR is data only.
"""
import base64
import json
import os
import re
import subprocess
import sys
import time

import yaml

import checklist
import reads

BRANCH = re.compile(r"picks/(\d{4}-\d{2}-\d{2})")


def gh(method, path, payload=None):
    cmd = ["gh", "api", "--method", method, path]
    if payload is not None:
        cmd += ["--input", "-"]
    r = subprocess.run(cmd, input=None if payload is None else json.dumps(payload),
                       capture_output=True, text=True)
    if r.returncode:
        raise reads.Invalid(f"GitHub API {method} failed: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout) if r.stdout.strip() else None


def select(data, body):
    """Return the issue reduced to ticked picks."""
    ticks = checklist.parse_ticks(body)
    ids = [p["id"] for p in data["picks"]]
    unlisted = [i for i in ids if i not in ticks]
    if unlisted:
        raise reads.Invalid("picks missing from the checklist: " + ", ".join(unlisted))
    chosen = {i for i, on in ticks.items() if on}
    # The file may hold fewer picks than the list if an earlier run stopped midway.
    gone = sorted(chosen - set(ids))
    if gone:
        raise reads.Invalid("ticked picks not in the file: " + ", ".join(gone))
    if not chosen:
        raise reads.Invalid("nothing is ticked. To reject the whole week, close the PR.")
    return {"date": str(data["date"]), "picks": [p for p in data["picks"] if p["id"] in chosen]}


def publish(repo, number, api=gh, issues_dir="issues", sleep=time.sleep):
    base = f"repos/{repo}"
    pr = api("GET", f"{base}/pulls/{number}")
    head = pr["head"]
    branch = BRANCH.fullmatch(head["ref"])
    if pr["state"] != "open" or pr.get("draft"):
        raise reads.Invalid("the PR must be open and not a draft")
    if pr["base"]["ref"] != "main":
        raise reads.Invalid("the PR must target main")
    if not head.get("repo") or head["repo"]["full_name"] != repo or not branch:
        raise reads.Invalid("only picks/YYYY-MM-DD branches in this repo can be published")
    date = branch[1]
    path = f"issues/{date[:4]}/{date}.yaml"
    files = api("GET", f"{base}/pulls/{number}/files?per_page=100")
    if [(f["filename"], f["status"]) for f in files] != [(path, "added")]:
        raise reads.Invalid(f"the PR must only add {path}")
    sha = head["sha"]
    blob = api("GET", f"{base}/contents/{path}?ref={sha}")
    data = reads.parse(base64.b64decode(blob["content"]).decode("utf-8"))
    errors = reads.validate(data, date)
    if errors:
        raise reads.Invalid("\n".join(errors))
    result = select(data, pr["body"])
    earlier = [(i["date"], p) for i in reads.load_tree(issues_dir) for p in i["picks"]]
    if os.path.exists(os.path.join(issues_dir, date[:4], f"{date}.yaml")):
        raise reads.Invalid(f"{date} is already published")
    errors = reads.duplicates(result["picks"], earlier)
    if errors:
        raise reads.Invalid("\n".join(errors))

    latest = api("GET", f"{base}/pulls/{number}")
    if latest["head"]["sha"] != sha or latest["body"] != pr["body"]:
        raise reads.Invalid("the PR changed while publishing. Comment /publish again.")
    if len(result["picks"]) != len(data["picks"]):
        text = yaml.safe_dump(result, sort_keys=False, allow_unicode=True, width=88)
        updated = api("PUT", f"{base}/contents/{path}", {
            "message": f"Keep ticked picks for {date}",
            "content": base64.b64encode(text.encode()).decode(),
            "sha": blob["sha"], "branch": head["ref"]})
        sha = updated["commit"]["sha"]

    # `sha` makes the merge fail if anyone pushed after our last read or write.
    for attempt in range(5):
        try:
            api("PUT", f"{base}/pulls/{number}/merge", {
                "sha": sha, "merge_method": "squash",
                "commit_title": f"Publish {date} (#{number})"})
            break
        except reads.Invalid:
            if attempt == 4:
                raise
            sleep(3 * (attempt + 1))  # GitHub recomputes mergeability after a push
    return len(result["picks"]), len(data["picks"])


def main():
    repo, number = os.environ["REPO"], int(os.environ["PR_NUMBER"])
    try:
        kept, total = publish(repo, number)
        message, code = f"Merged {kept} of {total} picks. The site deploy is next.", 0
    except reads.Invalid as e:
        message, code = f"Not published:\n\n```\n{str(e).replace('```', '')}\n```", 1
    print(message)
    gh("POST", f"repos/{repo}/issues/{number}/comments", {"body": message})
    return code


if __name__ == "__main__":
    sys.exit(main())
