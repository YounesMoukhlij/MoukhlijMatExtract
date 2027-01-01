# Evaluation protocol — garnet and NASICON solid electrolytes

Written on 2026-11-14, **before** any paper of this evaluation is drawn or looked at. Nothing in it may change
after the draw. A change made later is reported as a deviation, with its reason.

## 1 · What is measured

How well MoukhlijMatExtract extracts, from legally obtained papers on garnet and NASICON solid electrolytes:

- the **activation energy** (Ea) of ion transport;
- the **ionic conductivity** (σ) and the temperature it was measured at;
- the **diffusion coefficient** (D).

For each property:
- **precision** — the share of extracted values that are right;
- **recall** — the share of the values the papers report that were extracted;
- **F1**.

Each is given with a 95 % bootstrap interval (2,000 resamples, seed 20261114). The papers are resampled, not
the values, because the values of one paper are not independent.
Precision, recall and F1 are also reported **per field**, so a reader sees which part fails. A value marked `partly`
is wrong in the fields whose `true_` column is filled; a value marked `wrong` is wrong in every field.

| Field | Right when |
|---|---|
| number | the value and its unit, after conversion, match the paper within 1 % (or the paper's last digit) |
| material | the stored formula is the sample the value belongs to. A doped sample stored under its parent formula (Li7La3Zr2O12 for a Ta-doped sample) is **wrong**. "no formula" is right only if the paper gives no formula for the material; "no formula: 1 M LiPF6 in EC/DMC" is right if that is the liquid electrolyte measured |
| component | bulk, grain boundary or total, as the paper states; "assumed" counts as right only if the paper does not say |
| origin | experimental or computed |
| energy kind, attribution, mobile ion, temperature | `energy_kind`, this work / cited, the ion (the fields the article's ranking filters on) and the temperature. The workbook has no correction column for them: a wrong one is marked `partly`, with the right answer in `note`. A `partly` row with no `true_` column filled counts as wrong here |

A value is **fully correct** only when every field is right. That headline figure is the one compared with an earlier
check's 41 % (95 % interval 31–52 %, held-out round G of 2026-11-11, all solid electrolytes).

## 2 · Code and data

- **Code:** the commit tagged for the article (for example `v1.2.0`). It is recorded in `run_manifest.json`, with
  `uncommitted_changes: false`. No rule is changed between the extraction and the scoring.
- **Database:**
  - rebuilt from `~/MoukhlijMatExtract/WebScraping/papers_garnet_nasicon/downloaded papers` alone, into `web_output_garnet_nasicon`
    (`mme-local extract … --rebuild`, metadata lookup on);
  - legal copies only (`mme-eval sheet` draws no other).
- **Language model:** `en_core_web_sm 3.8.0`, recorded per paper (`extracted_with`).

## 3 · Held-out papers

Papers used before to develop or check the rules are left out of the draw. The lists of those used before this
protocol was written are no longer available (§ 8). For every list that exists (a text file of paper ids, one per
line, or a CSV with a `paper_id` column), `scripts/audit/heldout_source.py <database> Evaluation/heldout_source
<lists…>` writes a copy of the database without those papers, with `left_out.csv`, and the draw reads that copy.
Without any list, the draw reads the database itself, and the article says that some of the papers drawn may have
been used to develop the rules, which can make the scores optimistic.

## 4 · Draw and sample size

- **Draw:** `mme-eval sheet --source <database or Evaluation/heldout_source, § 3> --papers 60 --seed 20261114
  --out Evaluation/annotation_A.xlsx`.
  - The draw takes papers with and without extracted values alike, so that recall counts the values the tool
    missed.
  - Only the scientific articles about batteries are drawn (`mme/evaluation/subject.py`; by title, abstract and kind of
    document, never by the values extracted). The scores describe these articles, and the article says so.
  - Only papers with a recorded legal copy are drawn (the default; `--all-papers` is not used). A PDF
    deleted since the extraction is downloaded again; a paper whose PDF cannot be had is replaced by the next one at
    random, and the article gives their number (the Not found sheet).
- **Size:** 60 papers. The garnet/NASICON corpus gives about 1.1 activation energies per paper over all papers
  (737 values in 647 papers), and 3.5 per paper that has one. 60 papers give about 70 Ea values, plus the σ and D
  values. At p = 0.5 that is a 95 % half-width of about ±12 points for Ea precision. ±10 points needs about 96
  values: if the first 60 papers give fewer than 96 Ea values, draw 30 more with the same seed, decided now, not after
  looking: `--papers 90 --out Evaluation/annotation_A90.xlsx` on the same database holds the same 60 papers and 30
  more (for a database of more than about 1,000 papers); the marks of the first 60 are copied into it.

## 5 · Annotation

- **Annotator A** (the author) annotates all 60 papers in `annotation_A.xlsx`. For each paper, A:
  1. reads the whole PDF, tables and captions included;
  2. writes in the Missed sheet every Ea, σ and D that the paper reports and that the Values sheet does not have;
  3. sets each extracted value's `verdict` (correct / partly / wrong) and fills the `true_…` columns.

  Reading the paper before the extracted values limits anchoring on what the tool found.
- **Annotator B** (a colleague in solid-state ionics, not involved in the code):
  - annotates 20 % of the papers (12 of 60), in a copy of the workbook (`annotation_B.xlsx`). Their
    `paper_no` are drawn with `python -c "import random; print(sorted(random.Random(20261115).sample(range(1, 61), 12)))"`;
  - does so independently, without seeing A's answers.
- **Agreement:** `mme-eval agree Evaluation/annotation_A.xlsx Evaluation/annotation_B.xlsx`, reported as Cohen's κ
  per field. If κ < 0.6 on a field, A and B settle the differences and refine the guideline below. The settled
  version is used, and both κ (before) and the changes are reported.
- **Expected time:**
  - about 15–20 min per paper for a full annotation (every Ea, σ and D of the paper) — 60 papers take 15–20 hours
    for A;
  - about 3–4 hours for B.

### Guideline (what counts)

- **Ea:**
  - Count every value the paper reports for ion transport in a material.
  - An Arrhenius slope of conductivity or diffusion, a computed migration barrier and an NMR activation energy all
    count, each with its kind.
  - These are **not** an Ea of the material:
    - a difference between two energies ("0.06 eV lower than …");
    - a reaction or formation energy;
    - a charge-transfer (interfacial) energy;
    - a value only cited from another paper (count it with attribution "cited").
- **σ:** the value and its temperature. "Room temperature" is written as such; 25 °C and 298 K are the same.
  Total, bulk and grain-boundary values are separate.
- **D:** the value, its kind (tracer, chemical, self, from NMR/MD) and its temperature.
- **Material:** the exact sample. For a series ("x = 0.2–0.6"), each member that has its own value. Composites and
  polymer electrolytes are written as such (PEO–LLZO), never as their ceramic.
- **Ranges:**
  - "0.30–0.35 eV" for one sample is one value with its range, recorded as the paper gives it.
  - The tool stores two values. The scoring counts the pair as one value, right when both ends are.
- **Units:** as printed; the scoring converts.

## 6 · Scoring

```
mme-eval score --gold Evaluation/annotation_A.xlsx --seed 20261114 --out Evaluation/scores
```

No `--source` is given: the annotator's marks judge the values the workbook was made from.

**Baseline:** ChemDataExtractor on the same PDFs (`mme/evaluation/baselines/chemdataextractor_baseline.py`), scored by
adding `--predictions cde.csv` to the command above. It gives a paired comparison on the same papers.

**Reported:**
- precision, recall and F1 per property and per field, with intervals, and the accuracy `TP / (TP + FP + FN)`;
- κ per field;
- the CDE comparison;
- the five most frequent error causes, each with its count.

**Deposited with the dataset:** the workbooks, the scores and this protocol.

## 7 · What the result can support

| Fully correct Ea (lower bound of the 95 % interval) | What the article can claim |
|---|---|
| ≥ 80 % | The extracted values can be ranked directly; the ranking is reported with its uncertainty |
| 50–80 % | The extraction finds candidates; every value in the ranking is checked by hand before it is used |
| < 50 % | The extraction is a search aid; the ranking is built from checked values only |

The earlier figure (41 %, 31–52 %) is in the last row. If the ranking is built from values checked by hand, the
dataset must say which values were checked: the `verification` column of the rankings and ML datasets (the
Verify tab, activation energies) does.

## 8 · Changes since 2026-11-14

Made in December 2026, before any paper was annotated:
- **Held-out lists:** the lists of development papers were kept outside the repository and are no longer available.
- **Intervals:** every interval is a bootstrap over papers; the Wilson intervals first planned for proportions are not
  computed, because the values of one paper are not independent.
- **Fields:** the temperature is judged with the kind of energy, the attribution and the ion, which have no `true_`
  column.
- **Scoring command:** `--source` is not given, since with it the annotator's marks are not used.
