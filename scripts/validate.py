#!/usr/bin/env python3
"""Validate all issues, or one new file against a suggestion history.

  validate.py                                    # check issues/
  validate.py --new FILE --history DIR           # check FILE has no repeats
"""
import argparse
import sys
from pathlib import Path

import reads


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--issues", default="issues")
    ap.add_argument("--new")
    ap.add_argument("--history")
    a = ap.parse_args()
    if bool(a.new) != bool(a.history):
        ap.error("--new and --history go together")
    try:
        if a.new:
            if not Path(a.history).is_dir():
                raise reads.Invalid(f"history folder not found: {a.history}")
            data = reads.load_file(a.new)
            earlier = [(i["date"], p) for i in reads.load_tree(a.history)
                       if i["date"] != Path(a.new).stem for p in i["picks"]]
            errors = reads.duplicates(data["picks"], earlier)
            if errors:
                raise reads.Invalid("\n".join(errors))
        else:
            reads.load_tree(a.issues)
    except (reads.Invalid, OSError) as e:
        print(e, file=sys.stderr)
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
