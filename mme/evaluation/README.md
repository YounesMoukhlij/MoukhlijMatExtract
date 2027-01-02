# Evaluation — how accurate is the extraction?

`mme-eval` (or `python -m mme.evaluation`) measures how accurately MoukhlijMatExtract extracts **activation
energies, ionic and electronic conductivities and diffusion coefficients**, and every other property chosen in
the extraction settings, against values checked by a person. It reads the databases of parts 1 and 2 and writes into `~/MoukhlijMatExtract/Evaluation/`.

| Input | Output |
|---|---|
| `LocalExtraction/local_output/`, `WebScraping/web_output/` | `Evaluation/annotation.xlsx` (to annotate) |
| the annotated workbook | `Evaluation/scores/report.md`, `metrics.json`, `errors.csv` |

## In the window — Evaluate… (Local extraction, Web scraping, Classification and Ranking windows)

The window runs `sheet`, `score` and `agree` on the results folder of the window it was opened from. Its
**Settings** give what a written protocol fixes: the **Excel file** (one per annotator — `annotation_A`, a name alone,
goes in the Evaluation folder), the folder to **draw from** (and score again from), and the **random seed** of the
draw and of the bootstrap. A workbook's report goes beside it, in `scores_<its name>` (`scores_A` for
`annotation_A.xlsx`). Choosing a workbook made before reads its seed and folder back from its About sheet, and the
window opens on the settings last given for that results folder. `benchmark`, `gold` and `reference` run in the
terminal.

## 1 · Draw the papers — `mme-eval sheet`

```bash
mme-eval sheet                 # 60 papers, seed 7
mme-eval sheet --papers 100 --seed 3 --out Evaluation/second_round.xlsx
```

Papers are drawn **at random from every paper of the databases**, with or without extracted values, so the
recall is measured honestly. The same databases and seed always give the same papers. The workbook
records the date, the software version, the seed and a fingerprint of the databases (About sheet). An
existing workbook is never replaced without asking: in a terminal `mme-eval sheet` asks whether to delete it or keep
it (renamed `<name>.<date>.xlsx`), and so does the Evaluate window; `--force` keeps it, `--delete-old` deletes it,
without asking. The old workbook is touched only once the new one is whole: if drawing fails, it stays as it was.

A paper is checked against its PDF. One **deleted since the extraction** to free the disk is downloaded again, from the
legal sources of the job, into `<workbook>_pdfs/`: every paper can be drawn, not only those whose PDF happens to be
left. The `pdf_is` column of the Papers sheet says whether it is the very file the values were read from (its
checksum) or another one, whose page numbers can differ. A paper that cannot be downloaded again is replaced by the next
one at random, and listed in the **Not found** sheet: report how many in the article. With `--no-download`, and for a
folder that belongs to no job (your own PDFs), only the papers whose PDF is still on this computer are drawn (the
About sheet says how many are not). "open the PDF" in the Papers sheet, and on every row of
the Values sheet, opens that file itself, where the last extraction read it.

Every property is evaluated, not only the four transport quantities: the Values sheet lists the values of every
property chosen in the extraction settings (from `properties.csv` for the others: ionic radius, band gap, space
group, …), and the **Properties** sheet lists each one with its unit — the four, those chosen in the settings
(`run_manifest.json`) and those with values. The four keep their own units and tolerances; another property is
compared in the unit the extraction normalizes it to (Å, eV, GPa, …) within 1 %, or as the same text for a word
(a space group). The benchmark keeps to the four, the quantities every tool it compares looks for.

In the database of a job, only the **scientific articles about batteries** are drawn (`subject.py`): an article, a
preprint, a review or a conference paper whose title, or whose abstract twice at least, names a battery, its electrodes or
a conductor of its ions. A search also brings papers of other fields, which leave nothing to check. The rule never looks at
the values extracted, so the recall stays honest; the scores are those of battery articles, and the article must say so.
`--any-subject` draws from every paper. Your own PDFs (part 1) are not sorted.

Only papers with a recorded legal copy, and your own PDFs (part 1), are drawn, so the scores never rest on a copy
of unknown origin (`legal.py`). `--all-papers` draws from every paper.

The papers listed in **`papers_already_read.txt`**, beside the workbook, a file name or a DOI on each line, are never
drawn: those the extraction rules were written or checked with, on which the extraction would look better than it is.
The About sheet says how many there were.

## 2 · Annotate

Open the workbook; its **Guide** sheet says how. In short, paper by paper:

- **Values** sheet — every value extracted from the paper: `correct`, `partly` (a real value of the paper,
  with a field wrong: write the right one in the `true_` columns) or `wrong` (not a value of this property
  for a material of the paper), and for partly / wrong an `error_type`. A material “no formula” is a value read without the
  formula of its material (“the SPE”): right when the paper gives none, `partly` (formula in `true_material`) when it does. “no formula: 1 M LiPF6
  in EC/DMC” names a liquid electrolyte: right when that is the one.
- **Missed** sheet — every value the paper reports that the program did not find: its property from the
  drop-down list (the Properties sheet: every property of the extraction settings), its unit as written
  (eV, meV, kJ/mol; S/cm, mS/cm, S/m; cm²/s, m²/s; Å, nm, GPa, … for the others; empty = the unit the
  Properties sheet shows).
- **Papers** sheet — `done = yes` when the paper is finished. Only papers marked done are scored; a paper
  marked done with a value left without verdict is left out, and the report says so.

## 3 · Score — `mme-eval score`

```bash
mme-eval score                                   # the values the workbook was made from
mme-eval score --source LocalExtraction/local_output WebScraping/web_output   # a newer run
```

The values the workbook was made from are scored straight from your marks, for each property and overall:

| Count | What it is |
|---|---|
| **TP** | extracted values marked `correct` (every field right) |
| **FP** | extracted values marked `partly` or `wrong` |
| **FN** | values of the papers the program did not get right: marked `partly`, or in the Missed sheet |

- **precision** = TP / (TP + FP): of the values extracted, the share right;
- **recall** = TP / (TP + FN): of the values in the papers, the share extracted right;
- **F1** = 2 · precision · recall / (precision + recall);
- **accuracy** = TP / (TP + FP + FN), the Jaccard index of the extracted and the true values: of all the
  values involved (extracted, true, or both), the share the program got right;
- each with a **95 % bootstrap interval** (2,000 resamplings of the papers);
- precision, recall and F1 **field by field** (number, material, component, origin, and kind, attribution or
  ion or temperature), from the `true_` columns filled on the rows marked `partly`;
- precision by where the value was read (text or table), and the errors the annotators named;
- `errors.csv`: every false positive and false negative, with its paper, title and sentence.

Example: 200 papers, 300 values extracted (240 correct, 30 partly, 30 wrong) and 60 missed: precision
240/300 = 80.0 %, recall 240/330 = 72.7 %, F1 76.2 %, accuracy 240/(240 + 60 + 90) = 61.5 %.

A newer run (`--source`) or another tool (`--predictions`) has no marks of its own: its values are paired one
to one with the reference values (the rows marked correct, the rows marked partly with their corrections, and
the missed rows), for precision, recall and F1 at two levels — **value** (the paper reports that number for
that property) and **record** (… and for that material). Two values are the same value within 1 % (or
0.002 eV) for activation energies, and within 2 % on a log scale for conductivities and diffusion
coefficients.

## 4 · Agreement of two annotators — `mme-eval agree`

Give a copy of the same workbook to a second person (on at least 20 % of the papers), then:

```bash
mme-eval agree Evaluation/annotation_A.xlsx Evaluation/annotation_B.xlsx
```

It gives **Cohen's kappa** of the verdicts on the values both judged, the raw agreement, and the F1 of one
reference set against the other — the numbers a journal asks for to trust the reference set.

## 5 · Other tools on the same papers — `mme-eval score --predictions`

Run another extractor (ChemDataExtractor, …) on the PDFs of the annotated papers, write its values
as a CSV with the columns `paper_id` (the PDF file name, as in the workbook), `property`
(`activation_energy`, `ionic_conductivity`, `electronic_conductivity`, `diffusion_coefficient`),
`material`, `value` and — optional — `unit` (as written: meV, mS/cm, …), `component`, `origin`,
`confidence`; then:

```bash
mme-eval score --predictions chemdataextractor.csv
```

Each is scored exactly as MoukhlijMatExtract is, and `Evaluation/scores/comparison.md` puts them side by
side, with MoukhlijMatExtract's F1 minus each other's, its 95 % interval and a one-sided p-value from a
**paired bootstrap** (the same resampled papers for both systems).

## 6 · Against curated databases — `mme-eval reference`

```bash
mme-eval reference                      # OBELiX and the Liverpool Ionics Dataset
mme-eval reference --db obelix --limit 50
```

A curated database lists, for the papers it covers, the materials and conductivities careful readers
found. `reference` downloads the databases (at run time, from their publishers: they are not shipped
with MoukhlijMatExtract), fetches the **legal open copies of their papers** into
`Evaluation/reference/papers/` — apart from your databases — extracts them into
`Evaluation/reference/output/`, and looks for every curated entry of a paper it could read among the
extracted ionic conductivities: the same composition, the same value (within 0.1 decade, and within
2 %), a compatible temperature. `reference_report.md` gives the recall of the material and of the
record; `reference_comparison.csv`, every entry and what was found for it. Only recall is measured: a
curated database is not exhaustive, so a value it lacks is not an error.

Many of these papers are not open access: put their PDFs (from your institution) into
`Evaluation/reference/papers/` and run again — they are read too. Each step is skipped when already
done; Ctrl-C keeps what was fetched and extracted.

| Database | License | Cite |
|---|---|---|
| OBELiX | CC BY 4.0 | F. Therrien et al., arXiv:2502.14234 (2025); github.com/NRC-Mila/OBELiX |
| Liverpool Ionics Dataset | academic use with citation; commercial use only under licence | C. J. Hargreaves et al., *npj Comput. Mater.* 9, 9 (2023), doi:10.1038/s41524-022-00951-z |

Some papers cannot be fetched in one run (a site refusing for now, a network outage): the report counts
them as "failed", and running `mme-eval reference` again tries them again.

## 7 · ChemDataExtractor 2 baseline

The toolkit most used to build materials databases from papers (Mavračić et al., *J. Chem. Inf. Model.* 61,
4280 (2021)), given models for activation energies and conductivities the way the battery database of Huang &
Cole (*Sci. Data* 7, 260 (2020)) taught it its properties — `mme/evaluation/baselines/chemdataextractor_baseline.py`
(in the source code; it imports nothing of MoukhlijMatExtract). It needs older packages, so it runs in its own
environment:

```bash
python3.11 -m venv cde-venv
cde-venv/bin/pip install chemdataextractor2==2.4.1     # large: its neural models are downloaded at first use
cde-venv/bin/python mme/evaluation/baselines/chemdataextractor_baseline.py <folder of the annotated PDFs> -o cde.csv
mme-eval score --predictions cde.csv
```

On the papers of the curated benchmark (§ 6), the same file scores it beside MoukhlijMatExtract:

```bash
cde-venv/bin/python mme/evaluation/baselines/chemdataextractor_baseline.py Evaluation/reference/papers -o cde_reference.csv
mme-eval reference --no-fetch --predictions cde_reference.csv
```

It is slow: its BERT model takes about 5 s per paragraph on a laptop CPU (10–30 minutes a paper) and about
3 GB of memory per process. Two papers are read at a time by default (`--jobs`); a paper that takes more than
an hour (`--timeout`) is stopped and reported.

## 8 · Benchmark and gold standard

```bash
mme-eval benchmark --tool ChemDataExtractor=cde.csv    # against a keyword baseline and other tools
mme-eval gold --second Evaluation/annotation_B.xlsx    # the annotated papers as a public dataset (Zenodo-ready)
```

`benchmark` scores MoukhlijMatExtract, a keyword baseline and each tool given on the annotated papers
(`Evaluation/benchmark/`). `gold` packages the reference values into `Evaluation/gold_standard/<name>/`, with the
agreement of the two annotators when a second workbook is given. `--help` lists the options of each.

## make

```bash
make eval-sheet PAPERS=60 SEED=7
make eval-score GOLD=Evaluation/annotation.xlsx
make eval-agree FIRST=a.xlsx SECOND=b.xlsx
make eval-score PREDICTIONS="chemdataextractor.csv"
make eval-reference DB=obelix LIMIT=50
```
