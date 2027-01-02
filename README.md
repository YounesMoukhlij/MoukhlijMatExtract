<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/YounesMoukhlij/MoukhlijMatExtract/main/brand/mme-logo-on-dark.svg">
  <img src="https://raw.githubusercontent.com/YounesMoukhlij/MoukhlijMatExtract/main/brand/mme-logo.svg" alt="The MoukhlijMatExtract logo" width="457">
</picture>

# MoukhlijMatExtract (MME)

> Reads scientific papers on battery materials and builds a database of their ion-transport values, each one linked
> to the sentence, table or caption it came from.

[![tests](https://github.com/YounesMoukhlij/MoukhlijMatExtract/actions/workflows/tests.yml/badge.svg)](https://github.com/YounesMoukhlij/MoukhlijMatExtract/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/python-3.11%20to%203.15-blue)](https://github.com/YounesMoukhlij/MoukhlijMatExtract#install)
[![Platforms](https://img.shields.io/badge/platforms-macOS%20|%20Linux%20|%20Windows-lightgrey)](https://github.com/YounesMoukhlij/MoukhlijMatExtract#install)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](https://github.com/YounesMoukhlij/MoukhlijMatExtract/blob/main/LICENSE)

**Step-by-step guide:** [younesmoukhlij.github.io/MoukhlijMatExtractWebSite](https://younesmoukhlij.github.io/MoukhlijMatExtractWebSite)

---

## What it does

You give MME papers (PDFs) on **solid electrolytes, cathodes or anodes**. It finds four properties in them:

- activation energy
- ionic conductivity
- electronic conductivity
- diffusion coefficient

For every value it records:

- the material;
- the value in one common unit;
- the temperature;
- what was measured (bulk, grain boundary or total);
- whether it was measured or computed;
- **where it was printed:** page, sentence, table cell or figure caption.

Then MME can **classify** the materials by structure, **rank** them, and **export** a dataset for machine learning. The ranking and the datasets take the families the classification gives.

MME reads only your own PDFs and legal open copies. It never uses shadow libraries.

---

## Install

You need Python, 3.11 to 3.15, from [python.org](https://www.python.org/downloads/). Then, in a terminal:

**macOS and Ubuntu** (on Ubuntu, first `sudo apt install python3-venv python3-tk`)

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install https://github.com/YounesMoukhlij/MoukhlijMatExtract/archive/refs/heads/main.zip
```

**Windows**

```powershell
py -m venv .venv
.venv\Scripts\pip install https://github.com/YounesMoukhlij/MoukhlijMatExtract/archive/refs/heads/main.zip
```

That is all: everything MME needs comes with it. Two files are not on pip, so MME downloads them itself, once: the English
language model at the first extraction (13 MB), and what reads scanned pages at the first one it meets (4 MB).

- **Python from Homebrew:** the windows also need `brew install python-tk`. The terminal commands work without it.
- **[Tesseract](https://github.com/tesseract-ocr/tesseract)**, if you have it, reads the scanned pages instead, a little better.

---

## Start

```bash
mme-gui                       # Windows: .venv\Scripts\mme-gui
```

In a new terminal, first go back to the same folder; on macOS and Ubuntu, run `source .venv/bin/activate` again.

To have it among your programs, with its icon, run this once: `mme-gui --install-app` (macOS: the Applications folder ·
Windows: the Start menu and the Desktop · Ubuntu: the applications).

The main window opens with one card per step. Click **Open** on a card and follow the window. On first start, MME
offers to create its working folder, `~/MoukhlijMatExtract`, where all your files go.

### Good to know before a long step

| | |
|---|---|
| **Windows** | Close the result files in Excel before a step ends: Windows does not let a program replace an open file. Pause Windows Update before a step of many hours. |
| **Every system** | Enter your API keys, one per website (Elsevier, Wiley, OpenAlex …), nearly all free: without them fewer papers are found. Leave the laptop open and plugged in. Open the program once. Check a value against its paper before you publish it. Keep the PDFs for your own research. |

The button **Good to know** of the main window says more, and warns when something is missing on your computer.

---

## The steps

| Step | What it does | In the terminal |
|---|---|---|
| **1 · Your PDFs** | extracts the values from your own PDFs (put them in `~/MoukhlijMatExtract/LocalExtraction/papers/`) | `mme-local` |
| **2 · Papers from the web** | searches the literature, downloads the legal open copies, extracts them | `mme-web` |
| **3 · Classify** | gives every material its crystal family and its chemical family, and sorts them by both | `mme-classify` |
| **4 · Rank** | ranks the materials by activation energy or by room-temperature ionic conductivity, each with its family from step 3, with an HTML report | `mme-rank --open` |
| **5 · Machine learning** | exports a clean dataset, grouped by the families of step 3 | `mme-ml-export --family garnet --target Ea` |
| **Check the accuracy** | draws papers to check by hand, then scores the extraction | `mme-eval sheet`, annotate, `mme-eval score` |

You can use the windows, the terminal, or both: they do the same things.

- **Options of a command:** add `--help`, e.g. `mme-rank --help`.
- **The window of one step:** add `gui`, e.g. `mme-rank gui`.
- **Every command at once:** `mme help`.

---

## Searching the web (step 2)

Before the first search:

1. Put your e-mail in `~/MoukhlijMatExtract/.env`:
   ```
   MME_EMAIL=you@university.edu
   ```
   Unpaywall needs it to find open copies. It is sent only to OpenAlex, Crossref and Unpaywall.
2. Check the setup:
   ```bash
   mme-web run --check
   ```

API keys for other services (Scopus, Springer Nature, Elsevier …) open many more papers: enter them with
**API keys…**. Without any key, the open sources still work.

**What to search for** is set by a job file in `~/MoukhlijMatExtract/configs/`, in three folders:
`electrolyte/`, `cathode/` and `anode/`. By default MME searches solid electrolytes. Other jobs are ready: one for all
cathodes, one for all anodes, and one per material — electrolytes (`garnet.yaml`, `halide.yaml` …), cathodes
(`cathode_olivine.yaml`, `cathode_nmc_nca.yaml` …) and anodes (`anode_silicon.yaml`, `anode_graphite.yaml` …).
[All of them](docs/FAMILIES.md). For example, for cathodes:

```bash
mme-web run --job configs/cathode/cathode.yaml
mme-rank --domain cathode --source WebScraping/web_output_cathode
```

---

## What a value looks like

One row of `activation_energy.csv` (some fields left out):

| Field | Value |
|---|---|
| `material_formula` | Li6.25La3Zr2Fe0.25O12 |
| `activation_energy_eV` | 0.28 |
| `transport_component` | bulk |
| `data_origin` | experimental |
| `temperature` | 296.6 K |
| `structure` | garnet |
| `source` | Table 3, row: 0.25 · column: E a (eV) |
| `page` / `section` | 7 / Results |
| `confidence` / `needs_check` | 0.99 / no |

Values that may be wrong are marked `needs_check`. You can check them by hand in the **Verify** tab of each window,
next to their sentence and page.

---

## Where your files go

```
~/MoukhlijMatExtract/
├── .env                          your e-mail and API keys
├── configs/                      the job files of the web search (electrolyte/, cathode/, anode/)
├── LocalExtraction/papers/       ← put your own PDFs here
├── LocalExtraction/local_output/ the database of step 1
├── WebScraping/papers/           the lists of step 2 (CSV); its PDFs are in “downloaded papers”
├── WebScraping/web_output/       the database of step 2
├── SelectingTopMaterial/results/ the ranking
├── Classification/               the classes
├── Ready for ML/                 the ML datasets
└── Evaluation/                   the accuracy: workbooks, scores, benchmark
```

Each database comes as CSV, Excel and JSON. Every column is explained in its `data_dictionary.csv`.

---

## Help

- **In the program:** the **☰ Manual** button lists every command with every option. **⇄ Flow** shows the whole
  process and where you are.
- **Online:** the step-by-step guide at [younesmoukhlij.github.io/MoukhlijMatExtractWebSite](https://younesmoukhlij.github.io/MoukhlijMatExtractWebSite).
- **A problem or a question:** open an [issue on GitHub](https://github.com/YounesMoukhlij/MoukhlijMatExtract/issues),
  or write to [younes.moukhlij@usms.ac.ma](mailto:younes.moukhlij@usms.ac.ma).

---

## Author, citation and license

**Author:** Younes Moukhlij, PhD researcher on solid-state electrolytes at the Faculté Polydisciplinaire de Khouribga
(FPK), Université Sultan Moulay Slimane (USMS), and software-engineering student at 1337 Coding School.

**Cite:** if you use MME in your research, please cite it as given in
[`CITATION.cff`](https://github.com/YounesMoukhlij/MoukhlijMatExtract/blob/main/CITATION.cff), or with the **Cite
this repository** button on GitHub.

**License:** Copyright © 2026 Younes Moukhlij. MoukhlijMatExtract is licensed under the
[GNU AGPL-3.0-or-later](https://github.com/YounesMoukhlij/MoukhlijMatExtract/blob/main/LICENSE), with the additional
terms of [`NOTICE`](https://github.com/YounesMoukhlij/MoukhlijMatExtract/blob/main/NOTICE) that its section 7
permits. It comes WITHOUT ANY WARRANTY.

- Only the author changes the official version (this repository); no outside change is
  accepted ([`CONTRIBUTING.md`](https://github.com/YounesMoukhlij/MoukhlijMatExtract/blob/main/CONTRIBUTING.md)).
- Every copy keeps `NOTICE`, the copyright notice, the author's name and `CITATION.cff`.
- A modified copy must say so, with who changed it and when. It is never presented as the original or as endorsed
  by the author, and it may not be called MoukhlijMatExtract or MME.

The AGPL is required because MME reads PDFs with [PyMuPDF](https://pymupdf.readthedocs.io), which is AGPL-3.0.
The license covers the software, not the data it extracts: text quoted from a paper keeps that paper's own licence.
