# Making a release — the package, its tag and its DOI

The steps to release MoukhlijMatExtract, with a citable DOI. Run them from the
root of the repository, inside its virtual environment. Nothing here runs by itself: each step is yours.

## 0 · Before a release

| Check | Command | Must give |
|---|---|---|
| The tests | `python -m pytest -q` | every test passes |
| The worked example | `make demo` | the values of `resources/examples/expected_values.csv` (the demo test checks it) |
| A clean tree | `git status --short` | nothing: a release is built from a commit, never from uncommitted files |
| The version | `pyproject.toml` `version`, `CITATION.cff` `version` and `date-released` | the same new version; today's date |
| The changelog | `CHANGELOG.md` | "Unreleased" renamed to `[x.y.z] — YYYY-MM-DD` |

Choose the version with [semantic versioning](https://semver.org): a release that changes extracted values is at
least a minor version (1.2.0), so that a database can always be traced to the code that made it.

### For the article

| Step | Command | Gives |
|---|---|---|
| Annotate | `mme-eval sheet`, then the workbook | the reference values (papers marked done) |
| Benchmark | `mme-eval benchmark --tool ChemDataExtractor=cde.csv` | MME against the keyword baseline and other tools |
| Gold standard | `mme-eval gold --second <2nd annotator.xlsx>` | `Evaluation/gold_standard/<name>/`: upload it to Zenodo |
| Every table and figure | `make paper` | `~/MoukhlijMatExtract/paper/` with `RESULTS.md` and `environment.json` |

Run `make paper` from a clean commit: `environment.json` records `uncommitted_changes`, and a reviewer will read it.

## 1 · Build and check

```bash
rm -rf dist build
python -m pip install --upgrade build
python -m build                       # dist/moukhlijmatextract-x.y.z.tar.gz and -py3-none-any.whl
```

Look inside before giving it to anyone. Nothing of yours may be shipped:

```bash
unzip -l dist/*.whl | grep -Ei '\.env|ledger|sqlite|\.pdf|/tests/' && echo "STOP: a private file is in the wheel"
tar tzf dist/*.tar.gz | grep -Ei '\.env|ledger|sqlite|output/' && echo "STOP: a private file is in the source archive"
```

## 2 · Install the wheel in a clean environment

```bash
python3.11 -m venv /tmp/mme-check && /tmp/mme-check/bin/pip install dist/*.whl
/tmp/mme-check/bin/python -m spacy download en_core_web_sm
HOME=/tmp/mme-home /tmp/mme-check/bin/mme-local extract -i "$PWD/resources/examples/papers" -o /tmp/mme-out --offline
```

`HOME=/tmp/mme-home` keeps the check away from your own `~/MoukhlijMatExtract`. The extraction must give the 11
values of `resources/examples/expected_values.csv`.

## 3 · Tag, GitHub release and Zenodo DOI

```bash
git tag -a vX.Y.Z -m "MoukhlijMatExtract X.Y.Z"
git push origin vX.Y.Z
```

1. Turn on the repository in Zenodo's GitHub settings, once.
2. On GitHub, make a release from the tag: Zenodo archives it and gives it a DOI. `.zenodo.json` fills in its
   record.
3. Put the DOI in `CITATION.cff` (`doi:`) and in the README's *Cite* section, in the next commit.

`mme/app/tests/test_release.py` checks that the version is the same in `pyproject.toml` and `CITATION.cff`.
