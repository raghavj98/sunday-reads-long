# sunday-reads-long
Curated list of long form essays on topics I like

Site (after GitHub Pages is enabled): https://raghavj98.github.io/sunday-reads-long

## Layout
| Where | What |
|---|---|
| `main`: `issues/YYYY/DATE.yaml` | Approved picks, one file per week |
| `archive`: `suggestions/YYYY/DATE.yaml` | Every suggestion, including rejected ones |
| `scripts/`, `site/` | Validation, publishing and the site builder |

## Curating a week
1. Open the week's pull request.
2. Tick the picks you want.
3. Comment `/publish`. Only the repository owner's comment counts.

To reject a whole week, close the PR. The merge button publishes **every** pick.
To add a curator's note, set the optional `note` field on a pick.

## Adding a week
1. Write `suggestions/YYYY/DATE.yaml` on `archive`. Before committing, run this from a `main` checkout:
   `python scripts/validate.py --new FILE --history ARCHIVE_CHECKOUT/suggestions`
2. Create branch `picks/DATE` from `main` and copy the file to `issues/YYYY/DATE.yaml`.
3. Open a PR to `main` that changes only that file. Use the output of
   `python scripts/checklist.py issues/YYYY/DATE.yaml` as its description.

Leave ticking, `/publish` and merging to the curator.

## Fields
`date`, and a list of `picks` (1 to 10). Each pick needs `id`, `title`, `url`, `author`,
`publication`, `year`, `category` (`explainer`, `career`, `technical`, `retrospective`,
`research`), `reading_minutes`, `summary` and `access` (`free`, `partial`, `paywalled`).
`caveat` and `note` are optional. Text fields are single lines. Summaries must be original.

## Local use
```sh
pip install -r requirements.txt
python -m unittest discover -s tests
python scripts/validate.py
python scripts/build.py   # output in _site/
```
