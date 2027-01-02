# MoukhlijMatExtract — manual

How to install MoukhlijMatExtract (MME), use every part of it for solid electrolytes, cathodes and anodes, read
its outputs and measure its accuracy. Each user installs it and works on their own papers.

- **Every option of every command:** [COMMANDS.md](COMMANDS.md). It is generated from the commands themselves, so
  it is always complete.
- **Every column of every table:** [DATA_DICTIONARY.md](DATA_DICTIONARY.md).
- **What the program does not do well, with the measurements:** [LIMITATIONS.md](LIMITATIONS.md).

---

## Contents

1. [What MME does](#1--what-mme-does)
2. [Install and check the installation](#2--install-and-check-the-installation)
3. [Three ways to run a command](#3--three-ways-to-run-a-command)
4. [Where everything is saved](#4--where-everything-is-saved)
5. [Electrolytes, cathodes and anodes](#5--electrolytes-cathodes-and-anodes)
6. [Step by step](#6--step-by-step)
7. [Reading the outputs](#7--reading-the-outputs)
8. [Measuring the accuracy](#8--measuring-the-accuracy)
9. [What each run records](#9--what-each-run-records)
10. [Where the papers come from](#10--where-the-papers-come-from)
11. [Every command at a glance](#11--every-command-at-a-glance)
12. [Troubleshooting](#12--troubleshooting)

---

## 1 · What MME does

MME reads scientific papers (PDF) about battery materials and builds a database of their ion-transport data.
It covers three domains, each with its own search and its own database:

| Domain | Materials |
|---|---|
| Electrolytes | solid-state electrolytes: oxides, sulfides, halides, hydrides … |
| Cathodes | layered oxides, spinels, olivines and other polyanions, Prussian blues … |
| Anodes | graphite and hard carbon, Si/Sn/Sb alloys, titanates and niobates, conversion oxides, metal anodes |

**The data extracted:**
- **Values:** activation energies, ionic and electronic conductivities and diffusion coefficients, converted to
  common units. The electrode jobs also extract capacity, capacity retention, voltage and rate capability.
- **What each value is for:** the material, temperature, pressure, transport component (bulk, grain boundary,
  total, surface), measured or computed, the paper's own result or a cited one, the mobile ion, and, for
  activation energies, the kind of energy.
- **Where each value comes from:** paper, page, section, sentence, and the table or figure. A `basis` column says,
  for every answer, whether it was stated or assumed, and why.

**The parts:**

| Part | Command | Input | Output |
|---|---|---|---|
| 1 · Local extraction | `mme-local` | your PDFs | a database |
| 2 · Web scraping | `mme-dois`, `mme-web` | keywords and DOIs | legal open-access PDFs, then a database |
| 3 · Classification | `mme-classify` | one or more databases | every material with its crystal family and chemical family, sorted by both |
| 4 · Ranking | `mme-rank` | one or more databases, and the families of part 3 | materials ranked by activation energy or room-temperature ionic conductivity, with an HTML report |
| 5 · ML datasets | `mme-ml-export` | a class of part 3, or a database with the families of part 3 | one dataset for machine learning in `Ready for ML/` |
| Evaluation | `mme-eval` | a database and a person's checks | precision, recall, F1 with intervals; recall against curated databases |

**The window:** `mme-gui` opens one window with a button per part. Everything in this manual can also be done
from the terminal. In each window the main buttons (**1 · Fetch DOIs**, **Classify everything**, **Rank** …) are blue and
in bold; the one whose step is running is green.

---

## 2 · Install and check the installation

**Requirements:**
- Python, 3.11 to 3.15.
- On Ubuntu, `sudo apt install python3-venv python3-tk`: the first is for the first command below, the second for the
  windows. Python from python.org has both. With Homebrew's Python, the windows need `brew install python-tk`.

Everything else comes with the program. Two files are not on pip, and MME downloads them itself, once, into
`~/.moukhlijmatextract/extras`: the English language model at the first extraction (13 MB), and what reads scanned pages
at the first one it meets (4 MB). On a computer without internet, the message says which file to put there. If the
computer has the program Tesseract, it reads the scanned pages instead, a little better.

MME works the same on macOS, Windows and Ubuntu: the same commands, windows, files and results.

**The program alone**, on macOS and Ubuntu:

```bash
python3 -m venv .venv && source .venv/bin/activate      # the second part again in every new terminal
pip install https://github.com/YounesMoukhlij/MoukhlijMatExtract/archive/refs/heads/main.zip
```

On Windows, where `.venv\Scripts\` is written before every command (`.venv\Scripts\mme-gui`):

```powershell
py -m venv .venv
.venv\Scripts\pip install https://github.com/YounesMoukhlij/MoukhlijMatExtract/archive/refs/heads/main.zip
```

**From the source code** (gives the `make` shortcuts and the tests):

```bash
git clone https://github.com/YounesMoukhlij/MoukhlijMatExtract.git && cd MoukhlijMatExtract
make install            # .venv/, requirements.txt, the project
make install-locked     # instead: the exact versions of requirements.lock, if a newer package breaks something
```

Windows has no `make`. In the project folder, with the environment active:

```bash
pip install -r requirements.txt -e .
```

Then use the installed commands (`mme-gui`, `mme-local` …) wherever this manual writes `make …`.

**Among your programs:** `mme-gui --install-app`, once. It adds MoukhlijMatExtract, with its icon, to
`~/Applications` (macOS), to the Start menu and the Desktop (Windows), or to the applications (Ubuntu).

**Good to know before a long step.** The main window says this when it opens, until “Don't show this message again” is
ticked; its button **Good to know** says it again. It starts with the **API keys** to enter: each website, ✓ once its key
is there, and the button **API keys…** to enter them. It also looks at your computer, and warns in red when less than
10 GB are free, when the results are in a cloud folder (OneDrive, Dropbox …), or when the
computer cannot be kept awake.

- **Windows:**
  - Close the result files in Excel before a step ends. Windows does not let a program replace an open file: MME waits
    for you, 10 minutes at most; if the file stays open, that save is not made and the earlier file stays.
  - Pause Windows Update before a step of many hours: it can restart the computer. After a restart, start the step again;
    it goes on from what was saved.
- **Ubuntu:** the keep-awake switch needs `systemd-inhibit`, which Ubuntu has.
- **macOS and Ubuntu:** close a result file before a step ends. Excel, Numbers or LibreOffice keeps showing the old values,
  and saving there would put them back over the new ones.
- **Every system:**
  - Enter your API keys, one per website (Elsevier, Wiley, OpenAlex, Springer Nature …). Nearly all are free. The search
    works without them, but finds and downloads fewer papers.
  - Leave the laptop open and plugged in: closing the lid, or an empty battery, can stop the step.
  - Open the program once: two copies on the same job can spoil its results.
  - A thousand PDFs take about 5 GB.
  - Check a value against its sentence and its page before you publish it: some are read wrong.
  - Keep the PDFs for your own research: each publisher's licence says what is allowed.

**Check the installation:**

```bash
mme --version           # MoukhlijMatExtract <version> (mme)
mme help                # every command at a glance
make test               # source code only: the whole test suite (several minutes)
make demo               # two open-access example papers through every part -> resources/examples/output/
```

`make demo` should end with a database, a ranking and a classification in `resources/examples/output/`. Its values are
listed in `resources/examples/expected_values.csv`.

---

## 3 · Three ways to run a command

Every command runs in three equivalent ways. Use the one that suits you:

| Installed command | One command for all | From the source folder |
|---|---|---|
| `mme-local --input pdfs` | `mme local --input pdfs` | `make local INPUT=pdfs` |
| `mme-web --job configs/cathode/cathode.yaml` | `mme web run --job configs/cathode/cathode.yaml` | `make web JOB=configs/cathode/cathode.yaml` |
| `mme-rank --domain anode --kind arrhenius` | `mme rank --domain anode --kind arrhenius` | `make rank DOMAIN=anode KIND=arrhenius` |

**With `make`:**
- An option is written `NAME=value`, named after the option: `--min-confidence 0.5` is `MIN_CONFIDENCE=0.5`.
- A switch is on with `NAME=1`.
- `make help` lists every target and every option. `make <part>-help` prints a command's own help.

**Finding the options:** add `--help` to any command for its options. `mme commands` prints every option of every
command, and [COMMANDS.md](COMMANDS.md) holds the same.

**The windows** (`mme-gui`, or the `gui` of any command) fit the screen they open on.
- **Size:** each window opens centred, larger on a large screen, never larger than what the menu bar and the dock
  or taskbar leave. A dialog opens over the window it belongs to.
- **Resizing areas:** wherever two areas share a window, the line between them can be dragged:
  - the controls and the tabs;
  - the tabs and the Activity strip;
  - the ranking's two columns of settings, and its settings and its tables;
  - the Verify tab's list and page, and its details and page;
  - Classification's classes and materials.
- **Dragged lines:** a line you dragged stays where you put it; otherwise it follows the window as it is resized.
- **The activity log:** each window says what it does, line by line, in its Activity tab (ML datasets: at its bottom).
  Every line has its time and a word in colour: **STEP** (a step begins), **PART**, **DONE**, **INFO**, **NOTE**,
  **WARNING** or **ERROR**. The buttons above show every line, the warnings or the errors only. “Copy the log” takes the
  full messages, to send with a question.
- **Without a window:** `mme-web update`, `mme-web pdfs`, `mme-eval benchmark`, `mme-eval gold` and `mme-eval reference`
  run only in a terminal. ☰ Manual → Commands explains them first, then every other command.
- **Small screens:** when the controls do not all fit (a small laptop, or after a line was dragged up), they scroll
  with the mouse wheel or their bar. Nothing is cut off.

---

## 4 · Where everything is saved

Every command works in one folder, `~/MoukhlijMatExtract/`. Relative folders given to a command are read from
there. A job file or a DOI list named on the command line that is not there, but is in the folder the command was
started from (`--job configs/my_job.yaml` in a copy of the source code), is read from that folder instead.

A job's DOIs go to its own list (`search.doi_list` in the job file): `mme-dois --job configs/cathode/cathode.yaml` fills
`dois_cathode.csv`, never another job's list. `--out` chooses another file.

```
~/MoukhlijMatExtract/
├── configs/
│   ├── electrolyte/             job files: sse.yaml (all of them), garnet.yaml, halide.yaml, …
│   ├── cathode/                 cathode.yaml (all of them), cathode_olivine.yaml, cathode_lco.yaml, …
│   └── anode/                   anode.yaml (all of them), anode_silicon.yaml, …   (made when missing)
├── LocalExtraction/
│   ├── papers/                  your own PDFs (electrolytes); papers_cathode/, papers_anode/ for electrodes
│   └── local_output/            database of your PDFs;  output_cathode/, output_anode/
├── WebScraping/
│   ├── papers/                  lists (CSV) + search ledger (electrolytes); papers_cathode/, papers_anode/
│   │   └── downloaded papers/   the downloaded PDFs
│   ├── web_output/              database of the downloaded papers; web_output_cathode/, web_output_anode/
│   └── Fetch_DOIs/              DOI lists (dois.csv, dois_cathode.csv, dois_anode.csv)
├── SelectingTopMaterial/results/   the ranking;  results_cathode/, results_anode/
├── Classification/              by_property/ (every family), all_materials.csv
├── Ready for ML/                the datasets for machine learning (part 5)
└── Evaluation/                  annotation workbooks, scores, curated-database comparison
```

The windows open on the settings of the last time (boxes, numbers, folders, the job file). They are kept in
`~/.moukhlijmatextract/windows/`, one small file per window; delete a file to have that window as it was at first. An
option of the command line (`mme-web gui --workers 2`) holds for that opening only.

**What the program never does:**
- delete or change your PDFs (a damaged file it downloaded itself is deleted, to be downloaded again);
- extract a paper twice;
- overwrite a database it cannot read.

A rebuild (`--rebuild`) first moves the present database to `<output>/previous_<date>/`.

**Reading a database again without its PDFs.** A database made over months was read by several versions of the program.
Each value keeps its sentence, so today's rules can be applied to all of them:

```
python -m mme.extraction.reread <results folder>            # writes a copy in <results folder>/reread/
python -m mme.extraction.reread <results folder> --accept   # the copy takes the database's place
```

- The first command changes nothing in the database. In the copy, `reread_report.md` counts the values before and after,
  and `reread_changes.csv` lists every value corrected, moved or taken out, with its sentence and the reason.
- A value of a doped sample stored under its parent compound goes to the sample its sentence names ("improved to
  1.46 mS/cm through Ga doping": from `Li7La3Zr2O12` to `Ga-doped Li7La3Zr2O12`), in every table and in `database.json`.
  When the sentence does not say doped with what, the value goes to `unassigned_values.csv`.
- So does a value whose sentence names its material for something else (a composite with a polymer, an impurity, an example, the
  other side of a comparison): it goes to the compound the sentence gives it for, or to `unassigned_values.csv`.
- A formula that counts atoms no compound has goes: its values go to the compound it stands for when that is certain
  (`LiLaNbO53212`: `Li5La3Nb2O12`), or to `unassigned_values.csv`.
- The moving ion, the kind of energy (by the paper's title too), and whether a value is `cited`, are read again.
- An article held twice (two files, the same DOI and title) counts once.
- `--accept` keeps the files as they were in `previous_<date>/`. It refuses if papers were added since the copy was made.
- It cannot choose another material in any other case, read a value the database does not have, or read a table's cell
  again: that takes the PDF.

---

## 5 · Electrolytes, cathodes and anodes

**The domain setting:**
- **Where it is set:** in the job file (`extract.domain`) for the web, or with `--domain` for your own PDFs.
- **What it does:** it says what a database is about. It decides which values are flagged as being of a material
  of another kind: their `plausibility` reads `check: …` and the ranking leaves them out.
- **Rule:** keep one database folder per domain.

| Domain | Kept | Flagged |
|---|---|---|
| `electrolyte` | candidate solid electrolytes | electrode materials (transition-metal oxides and phosphates, layered, spinel, olivine), alloys, lithiated carbon, interphase compounds and simple salts (LiF, Li2CO3 …), molecules, composites with a polymer, gel or framework |
| `cathode` | cathode materials | solid electrolytes, interphase compounds and simple salts, alloys, lithiated carbon, molecules |
| `anode` | alloys, carbons, titanates, niobates, conversion oxides | solid electrolytes, interphase compounds and simple salts, molecules |

**In every domain**, a value stored under a parent formula whose sentence still names a doped sample is flagged ("the
Al-doped LLZO" saved as Li7La3Zr2O12), as is an energy that is not of ion migration (see `energy_kind` in § 7).

**One run of each domain:**

```bash
# Electrolytes
mme-web run --job configs/electrolyte/sse.yaml
mme-rank --domain electrolyte --kind arrhenius --origin experimental --attribution this-work

# Cathodes
mme-web run --job configs/cathode/cathode.yaml --output WebScraping/web_output_cathode
mme-rank --domain cathode --source WebScraping/web_output_cathode --kind arrhenius

# Anodes
mme-web run --job configs/anode/anode.yaml --output WebScraping/web_output_anode
mme-rank --domain anode --source WebScraping/web_output_anode --kind arrhenius
```

With make: `make web-cathode`, `make rank-cathode`, `make web-anode`, `make rank-anode`,
`make local-cathode`, `make local-anode`.

**One job per family of solid electrolytes.** `~/MoukhlijMatExtract/configs/electrolyte/` holds one job file per family, made
there when missing:
- **structure types:** `garnet`, `nasicon`, `lisicon`, `lgps`, `argyrodite`, `perovskite`, `antiperovskite`,
  `beta_alumina`, `oxide_structure` (spinel, pyrochlore, scheelite, brownmillerite, …);
- **chemical families:** `halide`, `complex_hydride`, `nitride`, `fluoride`, `mixed_anion`, `oxide_chemistry`
  (niobates, tantalates, zirconates, borates, silicates, …);
- **composition systems and material classes:** `sulfide_glass`, `lipon`, `polymer`, `hybrid` (composites, MOF, COF,
  plastic crystals);
- **by mobile ion:** `multivalent` (Mg²⁺, Ca²⁺, Zn²⁺, Al³⁺, Sc³⁺);
- `garnet_nasicon.yaml`, the two families of the screening article together.

**One job per class of electrode materials**, in `configs/cathode/` and `configs/anode/`:
- **cathodes:** `cathode_lco`, `cathode_nmc_nca`, `cathode_lithium_rich`, `cathode_spinel`, `cathode_olivine`,
  `cathode_polyanion`, `cathode_disordered_rocksalt`, `cathode_sulfur`, `cathode_conversion`,
  `cathode_sodium_layered`, `cathode_prussian_blue`, `cathode_multivalent`;
- **anodes:** `anode_graphite`, `anode_hard_carbon`, `anode_silicon`, `anode_alloy`, `anode_titanate`,
  `anode_niobium_oxide`, `anode_conversion`, `anode_mxene_2d`, `anode_lithium_metal`,
  `anode_sodium_potassium_metal`, `anode_zinc_magnesium_metal`.

[FAMILIES.md](FAMILIES.md) lists them all, with their structures and examples. A job file of your own goes in any of the
three folders, or in `configs/` itself.

Each has its materials' queries, topic words and exclusions, and its own DOI list, PDF folder and database. Choose
one as the job file of the Web scraping window, or run `mme-web run --job configs/electrolyte/halide.yaml`.

**Each job its own database.** Without `--output`, `mme-web` (and the Web scraping window) extracts a job's papers
into the folder beside its PDF folder: `WebScraping/web_output` for `WebScraping/papers`,
`WebScraping/web_output_NAME` for `WebScraping/papers_NAME`. So `--output` above only says what is done anyway, and
`configs/electrolyte/garnet_nasicon.yaml` goes into `WebScraping/web_output_garnet_nasicon`. In the window, the results folder
follows the job chosen, unless you chose a folder by hand. The ranking and classification windows offer these
databases without ticking them. The ranking window has the same filters as `mme-rank`, among them “Kind of Ea”
(`--kind`) and “Classes of” (`--domain`).

**The ranking classes:**
- **Electrolytes** (`criteria.toml`): Superionic < 0.25 eV, Performant < 0.30 eV, Acceptable < 0.40 eV, else
  Rejected.
- **Electrodes** (`criteria_cathode.toml`, `criteria_anode.toml`): Low barrier < 0.30 eV, Moderate barrier
  < 0.50 eV, else High barrier.

The electrode limits are starting points, not literature criteria. A study that uses them should set and justify
its own: copy the file and pass it with `--criteria my_criteria.toml`.

---

## 6 · Step by step

### 6.1 · Your own PDFs — `mme-local`

```bash
mme-local                                          # the PDFs of LocalExtraction/papers -> local_output/
mme-local --input ~/pdfs --output LocalExtraction/my_output
mme-local --domain cathode --input ~/pdfs/cathodes --output LocalExtraction/output_cathode
mme-local --offline                                # do not complete titles, DOIs and licences from OpenAlex
mme-local --rebuild                                # extract every PDF again
mme-local gui                                      # the same, in a window
```

Paywalled papers your institution gives you access to are read this way. They count as your own copies (§ 10).

### 6.2 · Papers from the web — `mme-dois` and `mme-web`

The job file (`configs/*/*.yaml`) holds:
- the search queries and years;
- the sources searched;
- the words that decide which papers are on topic: `topic_words`, `property_words`, `exclude_words` and
  `min_score`;
- the download folder;
- what is extracted, and the domain.

Edit it in a text editor, or with **Search settings…** in the window.

```bash
mme-dois --count 500                    # 1 · Fetch DOIs: up to 500 new DOIs for the job's keywords
mme-web run                             # 2 · Search (keywords + DOIs) and score each paper, then 3 · download and 4 · extract
mme-web run --stage fetch --limit 50    # 3 · download up to 50 approved papers (legal copies only), then extract
mme-web run --stage extract             # 4 · only extract what is downloaded
mme-web run --check                     # test the network, the API keys and the folders first
mme-web run --yes                       # approve every paper found without a review
mme-web run --snowball                  # also follow the citations of the papers kept (search.snowball)
mme-web run --update                    # only the papers published since this job's last search
mme-web update                          # the same for every job run before, one after the other
mme-web gui                             # the same steps as buttons, the review in a table
```

**How a paper is kept:**
- **Screening:** it is kept when its title and abstract score at least `min_score` on the job's words, and name a
  topic word.
- **Review:** with `screen.review: true` in the job file, the run stops after screening so you can check
  `WebScraping/papers/candidates.csv` (its `decision` column) before anything is downloaded. Then run
  `--stage fetch`. The shipped jobs say `false`: papers that pass the screening are downloaded.
- **Records:** every decision is recorded with its reason in the search ledger (`WebScraping/papers/ledger.sqlite`
  and `candidates.csv`).

**Learning from your decisions:**
- **What it learns from:** once you have decided 10 papers by hand, at least 3 yes and 3 no, a small model of
  your judgement is trained on them. A decision by hand is a yes or no given in the window, or one you changed
  from the proposal in `candidates.csv`.
- **What it does:** it reads the words of each title and abstract, and gives every paper still waiting its chance
  of a yes. This is the `model` column of the window and `model_yes` in `candidates.csv`. The review list then
  puts the most uncertain papers first: deciding those teaches the model most.
- **How good it is:** its accuracy on your own decisions (5-fold cross-validation) is written in the log each time
  it is trained.
- **What it never does:** decide. The job's words still propose, and you decide.

**Keeping a database current** (`mme-web update`):
- **What it does:** every job that has been run is searched again, only for the papers published since its last
  search. New papers are screened, downloaded and extracted into the job's own database as usual.
- **Years, not days:** the sources take years, so the search starts at the year of the last search. A paper
  already in the ledger is not taken twice.
- **Left alone:** jobs never run.
- **Once a month:** schedule it. On macOS or Linux, `crontab -e` and the line
  `0 6 1 * * cd ~ && mme-web update >> ~/MoukhlijMatExtract/update.log 2>&1` (6 a.m. on the 1st). On Windows, a
  Task Scheduler task running `mme-web update`.

**Citation snowballing** (`search.snowball: true`, `--snowball`, or "Follow the citations of the papers kept" in
Search settings…). Keyword searches miss papers that use other words. Snowballing finds them the way a systematic
review does:
- **Seeds:** every paper kept so far (decision `yes`) that has an OpenAlex record.
- **Backward:** OpenAlex gives the papers each seed cites.
- **Forward:** OpenAlex gives the papers citing each seed, the most cited first, up to `search.snowball_citing`
  (100 by default).
- **Screening:** both sets are kept to the job's years and kinds of work. What is new is screened with the job's
  words like any other paper.
- **Records:** each such paper says how it was found in `found_by` (`snowball: cites W…` or
  `snowball: cited by W…`).
- **Repeats:** a seed is not asked again for 30 days, unless `--refresh`.
- **Rounds:** run the search again to snowball from the papers the last round kept.

**The publisher's XML.** At the end of a download, the XML of the open-access papers is saved beside their PDF (Europe
PMC, no key needed), and the next extraction reads the text from it. Papers read from their PDF before are read again
once, except those with values you checked by hand. It is turned off, or extended to the papers of the database whose PDF
was deleted, in “Webscraping settings…” (`fetch.xml`, `fetch.xml_database`). An XML in this format (JATS) that you put
beside a PDF yourself, under the same name, is read too.

### 6.3 · Ranking — `mme-rank`

```bash
mme-rank                                              # every database found, every component apart
mme-rank --rank-by ionic-conductivity                 # by ionic conductivity at room temperature
mme-rank --all-values                                 # every value in range, not only the strict ones (below)
mme-rank --kind migration_barrier                     # another kind of energy than arrhenius (§ 7)
mme-rank --origin experimental --attribution this-work   # measured values, from the papers' own work
mme-rank --component bulk --element Na --top 20
mme-rank --domain cathode --source WebScraping/web_output_cathode
mme-rank --policy optimistic                          # a material's lowest value instead of its median
mme-rank --include-flagged                            # also rank the values flagged check: …
mme-rank --verified-only                              # only the values checked by hand (the Verify tab)
mme-rank --bootstrap 5000                             # more resamplings for the rank intervals (0: none)
mme-rank --open                                       # and open the HTML report
```

**Strict by default.** Only materials that hold the ion said to move in them, with 3 values or more from 2 papers or more,
of one kind of energy (`arrhenius`, unless `--kind` names another) or, for a conductivity, at a temperature the paper
states. For a cathode or an anode the material need not hold the ion (graphite). A small database may have no such
material: `--all-values`, or *Strict* unticked in the window, ranks every value in range.

**How a material is ranked:**
- **Components:** bulk, grain boundary and total are ranked apart, never mixed.
- **Its value:** by default the median of its values, each counting the same.
- **Its class:** read from the criteria file.
- **A composition not fully stated:** a doped sample without its amount (`Ga-doped Li7La3Zr2O12`) and a series without
  its x (`Li1+xAlxTi2-x(PO4)3`) are entries of their own, marked in `checks`. `--stated-composition-only` (*Only
  definite compositions* in the window) leaves them out.
- **The report:** shows every value behind each material, with its sentence and page.

**How sure each rank is** (columns `rank_95`, `p_top10`, `evidence` of every table, and the report):
- **Rank interval:** the values of every material are resampled 1,000 times (fixed seed) and the materials
  ranked again each time. `rank_95` is the 95 % interval of a material's rank, and `p_top10` the share of
  resamplings that put it in the top 10.
- **Evidence tier:** A = 3 values or more from 2 papers or more; B = 2 values or more; C = a single value. A
  tier-C material has no spread of its own, so how sure its rank is cannot be said: `rank_95` is “one value”.

**The Arrhenius cross-check.** When a paper gives a material's conductivity at two temperatures or more, they
yield an activation energy of their own. Both conventions are fitted: ln(σT) and ln σ against 1/T. A reported
value that neither fit matches within 0.05 eV (or 20 %) is flagged: the check "Arrhenius fit disagrees" beside
the material, and `arrhenius_check` beside each value. Cited values and room temperature alone are not checked.
`python -m mme.extraction.arrhenius <database>` lists the disagreements. It flags a value to look at; it never
removes one. It says which of the two lines the reported value is closest to (they differ by about 0.03 eV at room
temperature), the R² of that line, and whether the slope changes along it. Conductivities that lie on no line (R² below
0.90) are of different samples and check nothing.

**The physics check.** The values one paper gives of one material are set against each other:
- **Nernst–Einstein:** a conductivity and a diffusion coefficient at the same temperature give the density of mobile
  ions, σ·kB·T/(q²·D). It has to be between 10^19 and 10^24 per cm³. Chemical diffusion coefficients are not compared.
- **Prefactor:** an activation energy and the conductivity at room temperature give the σ0 of σT = σ0·exp(−Ea/kBT).
  An attempt frequency of 10^13 Hz gives about 10^4.4 S·K/cm; 10^2 to 10^7 is usual, and between 10^0 and 10^10 is
  accepted.

Each value the paper gives something to set against has a verdict, that of its partner that agrees best: `agrees`,
`unusual` (accepted, but outside the usual range) or `disagrees`. It is said in the Verify tab and as `physics_check` in
the ranking's `values.csv` ("nothing to compare" for the other values). Either number of a pair may be the wrong one, so
nothing is removed. The limits are conventions of this program, explained in `mme/extraction/physics.py`; what they find
and miss is measured in [LIMITATIONS.md](LIMITATIONS.md). `python -m mme.extraction.physics <database>` says how many
values could be judged, how many lie far from the same material in other papers, and lists what disagrees.

**Checking the values by hand — the Verify tab** (windows 1 and 2):
- **What it shows:** every value with its sentence, beside the page of the PDF it was read from (the sentence marked
  on it). When the PDF is no longer in its folder, **Open the article (DOI)** opens it on its publisher's site.
- **Check:** the activation energies, ionic conductivities, electronic conductivities or diffusion coefficients.
- **Values:**
  - *every value*: the most worth checking first — those the Arrhenius cross-check disputes, those the extraction
    flagged, then the best ones (those that would lead a ranking). Those far from the other papers come right after the
    disputed ones, in purple;
  - *behind the top candidates* (activation energies): the values the best-ranked materials rest on, in the order of
    the ranking. Choose the **Ranking** (one for each ion and transport component) and how many of its **first**
    materials. The database is ranked by the settings of your last saved ranking of it, else by the defaults. A value
    marked wrong or corrected can change the ranking: **Rank again** brings the list up to date. Check, rank again,
    and go on until nothing is left to check;
  - *far from other papers*: only those, the furthest first;
  - *the clean set*: the paper's own values, measured, not flagged by the extraction; Arrhenius activation energies,
    and the other properties near room temperature (288–308 K). Paper by paper;
  - *Ea and σ of one material*: the clean values of the materials with both an activation energy and an ionic
    conductivity, of the same component, in one paper. Check them under both properties.
- **Family:** one crystal family, as 3 · Classification gave it (as the extraction read it before a classification).
- **Your verdict:** **✓ Correct** (c), **✗ Wrong** (w), or **✎ Correct it…** (e) to put right the material,
  number, temperature (`450 °C`, `298 K`, `room temperature`), component, mobile ion, origin, attribution or kind of
  energy. *Correct* means that everything shown is right, the temperature too. **↺ Undo** (u) takes a verdict back.
- **Where it is kept:** `~/MoukhlijMatExtract/Verification/<database>.csv`, outside the database. Rebuilding or
  deleting a database never loses it. The other properties have a file each (`<database>.ionic_conductivity.csv`).
- **Compare papers…:** one material's values side by side, from every paper that gives one: on a scale (filled dots are
  a paper's own results, hollow ones are cited; the shaded part is where most papers lie) and in a table. **Check it**
  goes to the value in the list, beside its page.
  - *Compared with what:* the same composition, mobile ion, component, origin and kind of energy, and the same phase
    when both papers state it. Conductivities and diffusion coefficients: near room temperature only (288–308 K).
  - *Far:* at least three other papers measured it, and the value is more than 0.15 eV (a factor of 10 for the other
    properties) from their median, and more than three times their own spread. A paper counts once, whatever its number
    of rows; cited values are judged but are no evidence.
  - Far does not mean wrong: a denser or purer sample may well be far. When most of the others were misread, it is the
    right value that looks far. Look at the page.
- **Arrhenius plot…** (at the top right of the tab): reads an activation energy that a paper gives only as an Arrhenius
  plot. The PDF must be in the folder of the PDFs; when none is, the window says where to put it.
  1. Choose a plot on the left (papers with such a figure and no activation energy), or stay on the paper selected.
  2. Say what the axes show, click two ticks on each, far apart, and type the numbers printed at them. Zoom in first.
  3. Click the points of **one** sample. The energy, its error and R² follow each click; Backspace takes one back.
     The error is the scatter of the points around the line, not the accuracy of the clicks.
  4. Say the material and the mobile ion, and the component when the paper gives it, then **Save the value**. The axes
     stay for the next sample.

  The σT or σ of the axis is kept as the paper plots it: the two give energies a few hundredths of an eV apart. The
  values are in `Verification/<database>.digitized.csv` and count as checked (*Correct*). The ranking reads them only
  where the paper prints no value for that material; the ML datasets and the count of the results do not show them.
- **AI opinion… (optional, off until you turn it on):** an AI model rereads the sentence of a value and says whether it
  agrees with the extraction: is the number the right quantity, and of the right material?
  1. Install [Ollama](https://ollama.com) (free) and start it. The program does not install it.
  2. **AI opinion…** lists five models, Qwen3.5 2B, 4B, 9B and 27B and Gemma 4 31B, and says which this computer has
     the memory for; the ones too large for it are shown but cannot be chosen. **Download** asks first (3 to 20 GB).
  3. Choose a model and tick **Use the AI second opinion in the Verify tab**.
  4. **Ask the AI** goes through the values listed, in their order; the same button stops it. Choose a short list first,
     such as *behind the top candidates*: a value can take several seconds. It stops when another
     step of the program starts, to leave it the memory; ask again afterwards.
  - *What it answers:* **agrees**, **disagrees** or **can't tell**, in the **AI** column and the details of the value.
    *Values: the AI disagrees* lists those to look at first.
  - *What it reads:* the sentence and title kept in the database (for a table: its caption, row and column), and the
    materials to choose from. It is not told which one the extraction chose. A material named elsewhere in the paper is
    often "can't tell".
  - It never changes a value, a check, the ranking or the datasets. The model runs on this computer: no text of a paper
    is sent out.
  - *How far to trust it:* the window counts how often the model was right on the values you checked by hand. Check at
    least 50 before relying on it; small models make more mistakes.
  - *Where it is kept:* `~/MoukhlijMatExtract/AI opinions/`, with the model, its exact version and the question asked:
    what a journal asks to be told in the methods.
- **After a new extraction:** a value is known by its paper, page, sentence, number and material. One you found correct
  that is now read with another temperature, label or material keeps what you said, as a correction. When it is not
  sure which value a check was of, or it was marked wrong as another material, the value is to check again and the tab
  tells what you said before.
- **In the ranking and the ML datasets**, for the property ranked or exported: a value marked wrong takes no part; a corrected one takes part as corrected; "Verified
  values only" (`--verified-only`) ranks the checked values alone. Each table says how many of a material's
  values were checked (`verified`).

**For a publication:**
- Rank one kind of energy, one origin and one mobile ion at a time.
- Check by hand at least the values behind the materials you report, and rank with `--verified-only`.
- Report the number of independent papers behind each material, its rank interval and its evidence tier.

**Computed data beside the ranking** (`mme-rank --materials-project`, with a free `MP_API_KEY`). In the Ranking
window:
- **What it is for:** facts on each ranked material, in a file beside the ranking. It is optional: the ranking never uses
  them, and no rank changes with them.
- **The key:** press **Materials Project key…**, type your own key (hidden; tick **Show the keys** to read it back) and press
  **Save**. It is kept with your other keys, in `~/MoukhlijMatExtract/.env`, which is never shared. A red badge beside the
  button says that Materials Project refused it.
- **No key yet:** **Get a free key**, in that window, opens the page where one is had.
- **The entries:** tick **write each material's entry** before **Rank**.

- **What it writes:** `materials_project.csv` beside the ranking, with each ranked material's Materials Project
  entry: its stability (energy above the convex hull), band gap, space group and a link to its page.
- **Matching:** by reduced formula (Li12P2S10Cl2 is Li6PS5Cl), keeping the most stable entry.
- **No entry:** doped and non-stoichiometric compositions seldom have one, and their row says so.
- **The ranking itself:** unchanged.
- **ICSD:** needs a paid licence, so it is not asked.

### 6.4 · Classification — `mme-classify`

```bash
mme-classify                            # every database -> Classification/by_property/
mme-classify --source WebScraping/web_output_cathode --out Classification_cathode
```

It writes everything into one folder, `Classification/by_property/`, by crystal family (`crystal_structure/garnet/`) and
by chemical family (`structure_families/oxide/`). In each family:
- `all_values/`: every value, with the materials and papers — a database that `mme-rank --source` can rank on its own;
- one folder per property, then per mobile ion, type and origin: the clean, comparable values only (the papers' own
  results, flagged values left out, Arrhenius energies, conductivities at room temperature).

### 6.4b · Datasets for machine learning — `mme-ml-export`

**5 · ML datasets** in the main window asks step by step: the family (a class of § 6.4, or a whole database), the
property (activation energy, ionic or electronic conductivity, diffusion coefficient), the transport component,
measured or computed, then the filters. Each choice shows how many values it keeps. **Generate the dataset for ML**
writes it.

```bash
mme-ml-export --list                                                       # the families and their values
mme-ml-export --family garnet --target Ea --component bulk --origin experimental
mme-ml-export --family NASICON --target sigma --temperature room --ion Li+
mme-ml-export --family NASICON --target Ea --ion all                       # every mobile ion in one dataset
mme-ml-export --family garnet --target Ea --verified-only --min-values 2   # checked by hand, 2 values or more
mme-ml-export --settings "Ready for ML/<name>/settings.json"               # the same dataset again
mme-ml-export gui                                                          # the window
```

**The mobile ion** (`--ion`, or **Mobile ion** among the filters of the window):
- `each`, the default: one dataset per ion, `…_Li`, `…_Na`, …;
- `Li+`, `Na+`, …: the dataset of that ion only;
- `all`: one dataset with every transport ion, `…_all_ions`. Its `mobile_ion` column says which ion each row is of, and
  a material with values of two ions has a row for each. Give that column to the model as a feature. The datasheet
  counts the materials, values and papers of each ion. Values no conducting ion carries (electrons, Co) stay out.

An electronic conductivity (`--target sigma_e`) is carried by electrons: it has one dataset, never split by ion.

**What a dataset folder holds** (`~/MoukhlijMatExtract/Ready for ML/<name>/`):
- `dataset.csv`: one row per material (and mobile ion, in its `mobile_ion` column), the median of its values as `target` (`log10_target` for conductivities and
  diffusion coefficients), their spread, the number of values and papers, and a `group` column for grouped splits;
- `values.csv`: every value kept, with its paper, page and sentence;
- `excluded.csv`: every value left out, with why;
- `README.md`: a datasheet of the selection; `settings.json`: the settings, to make it again.

**Defaults:** the paper's own results, Arrhenius activation energies, values the extraction flagged left out. The
checks of the Verify tab apply: a value marked wrong is left out, a corrected one is taken as corrected.

**Before training:** split by `group` or `material`, never by row; prefer the values checked by hand; add the
composition descriptors yourself from `material_formula` (for example with matminer).

---

## 7 · Reading the outputs

Each database folder holds linked tables, as CSV files, one workbook (`database.xlsx`) and `database.json`:

| Table | One row per |
|---|---|
| `papers.csv` | paper: bibliographic data, licence, where the copy came from, file SHA-256, code version |
| `activation_energy.csv`, `ionic_conductivity.csv`, `electronic_conductivity.csv`, `diffusion_coefficient.csv` | value of that quantity, in eV, S/cm, S/cm, cm²/s |
| `properties.csv` | every property value (capacity, voltage, band gap …) |
| `materials.csv` | material mention |
| `relations.csv`, `tables.csv`, `figures.csv`, `equations.csv`, `workflow.csv`, `methods.csv`, `summary.csv` | link, table, figure, equation, step, setting, paper |

**The columns that matter most when using the data** (every column: [DATA_DICTIONARY.md](DATA_DICTIONARY.md)):

| Column | Meaning |
|---|---|
| `plausibility` | `in range`, or `check: <why>` (out of range; electrons; a material of another domain; a doped sample stored as its parent; an energy that is not of ion migration). The ranking leaves out `check:` values unless `--include-flagged` |
| `needs_check` | `no`, or `yes: <reasons>`: the values most worth a person's look (unusual formula, material from another sentence, table text, low confidence …) |
| `energy_kind` | activation energies only. `arrhenius` (long-range: impedance, molecular dynamics, PFG-NMR), `migration_barrier` (static barrier of one hop: NEB), `bvse`, `local_hop` (NMR relaxation, QENS), `vtf`, `rotation`, `charge_transfer`, `electron_transfer`, `reaction`, `unspecified`. Different kinds are different quantities |
| `diffusion_kind` | diffusion coefficients only. `tracer`, `self` (NMR, molecular dynamics), `jump`, `chemical` (GITT, Warburg), `prefactor` (D0), `unspecified`. A chemical one holds the thermodynamic factor: never set it against the others |
| `data_origin`, `attribution`, `transport_component`, `mobile_ion`, `temperature` | measured or computed, own or cited, bulk / grain boundary / total / surface, the moving ion, the temperature (range) the paper states |
| `assumed_temperature`, `assumed_pressure` | the default taken when the paper states none; `NONE` when it does |
| `basis` | for each answer above: `stated (…)` with the words, `paper (…)`, `assumed (…)` with the reason. `n_assumed` counts the assumed ones |
| `material_link` | how the value was tied to its material. `paragraph_topic` and `previous_sentence` (taken from the context) are the least reliable |
| `sentence`, `page`, `section`, `source` | where to check the value in the paper |

**Charts of the work done.** **📊 Statistics…**, beside **Browse the CSV files…** in Local extraction, Web scraping,
Ranking and Classification (and in ML datasets once a dataset is made, and in **Evaluate…**), draws the statistics of
that window's results: the corpus funnel, the sources and publishers, the values by property, component and origin,
their distributions, the classes, the scores. **Save the charts** writes each one as a 300 dpi PNG into
`~/MoukhlijMatExtract/Statistics/PNG/` and as an SVG into `~/MoukhlijMatExtract/Statistics/SVG/`, named after the
window, the job, the chart, the date and the time.

**Everything tracked, by time.** **🕘 Tracking…**, beside **📊 Statistics…** in Local extraction and Web scraping,
shows what the part has tracked, read from its own records and read again by itself while a step runs (● Live):

| Tab | What it shows | Read from |
|---|---|---|
| Timeline | every download and every PDF read, newest first | `download_log.csv`, `extraction_log.csv` |
| Downloads (web) | where each paper to download stands now: to download, downloaded, extracted, not downloaded (why, what to do), waiting, damaged, PDF deleted | the ledger, `download_status.csv` |
| Extractions | what came of each PDF: extracted (how many values), no data, damaged, failed, a copy; whether it is still in the folder | `extraction_status.csv` |
| Runs | each download and each extraction: when, how long, what it did | `download_log.csv`, `run_manifest.json` |

A card per result above the tabs, with its count, shows only those lines (clicked again: all). The search box, the
period (today, last 7 or 30 days) and **Export this view (CSV)** work on the tab shown. Double-click a line: its PDF,
else its page; right-click: open the PDF, show it in its folder, open the page, copy, delete the selected extracted
PDFs.

**Damaged PDFs, and deleting a PDF.** A PDF that cannot be read (cut short, or a web page saved under `.pdf`) is
*damaged*: it is not extracted, and it is listed first. One the web part downloaded is moved to the Trash by itself, at
the end of the extraction or at the start of the next **3 · Download**, which looks for a good copy. A damaged PDF of
your own stays, and is tried again by every extraction: put a good copy in its place, or delete it. A PDF already extracted is never downloaded again, even once deleted: its values
are in the database. **Delete the extracted PDFs…**, after every extraction (the results card) and in the Tracking
window, moves those PDFs to the Trash to free the disk, with the copies of them (the same file under another name, read once)
and the damaged PDFs left; failed and not yet extracted PDFs are kept, and so is a file whose content is not one the
database has read.

---

## 8 · Measuring the accuracy

Extracted values must be checked before they support a conclusion. The measured precision is in
[LIMITATIONS.md § 2](LIMITATIONS.md). The tools to measure it again:

```bash
mme-eval sheet --papers 60              # papers drawn at random -> Evaluation/annotation.xlsx (a Guide sheet inside)
#   a person marks each value correct / partly / wrong, and adds the values missed
mme-eval score                          # precision, recall, F1, accuracy, and field by field, with 95 % intervals
#                                         -> Evaluation/scores/report.md
mme-eval agree a.xlsx b.xlsx            # two annotators: Cohen's kappa and F1 between them
mme-eval reference                      # recall against the curated OBELiX and Liverpool databases
mme-eval score --predictions other.csv  # another tool scored on the same papers, side by side
mme-eval benchmark                      # against a keyword baseline (and other tools: --tool NAME=CSV)
mme-eval gold                           # the annotated papers as a public dataset
```

**Your database against the curated ones** (`mme-eval reference --against WebScraping/web_output_garnet`):
- **What is compared:** each room-temperature material of OBELiX and of the Liverpool dataset is looked for in
  your results folder, from any paper (Li6PS5Cl and Li12P2S10Cl2 are the same material). Where both have it, the
  median of your room-temperature conductivities is set against the median of theirs.
- **What it gives:** how many of their materials your database holds, the share of those whose values agree
  within 0.1, 0.5 and 1 decade, and every material in `Evaluation/reference/against_<folder>.csv`.
- **The same papers:** a second table takes only the curated entries whose very paper is in your database, and says how
  many were found, with the same value or another (`same_papers_<folder>.csv`). This is the fairest measure of what the
  extraction misses.
- **What it does not give:** precision, since a curated database is not exhaustive.
- **Values compared:** these databases record conductivities, not activation energies.

**How it is done:**
- **Sampling:** papers are drawn with a fixed seed (`--seed`), so the same draw can be repeated.
- **Intervals:** they resample whole papers.
- **Default draw:** only papers with a recorded legal copy (and your own PDFs) are drawn, unless `--all-papers`.
- **Papers already read:** those listed in `Evaluation/papers_already_read.txt`, a file name or a DOI on each line, are
  never drawn. List there the papers the extraction rules were written or checked with: measured on them, the
  extraction would look better than it is.

**For a publication:**
- Annotate the papers the results rest on, with two people on part of them.
- Report the κ, and deposit the workbooks with the dataset.

---

## 9 · What each run records

Each database says how it was made, so you can always tell where a value of yours comes from:

| What | Where |
|---|---|
| The program | the version of every run, in `run_manifest.json`, and of every paper (`extracted_with` in `papers.csv`) |
| The computer | Python, platform, package versions, Tesseract and the language model, in each run manifest |
| The settings | each run's command and settings (input, output, properties, domain …) in `run_manifest.json`; the job file for the web |
| The papers | `papers.csv`: DOI, source, licence, retrieval date and SHA-256 of each PDF |
| The files | each run manifest lists the rows and SHA-256 of every file it wrote |
| The random draws | `--seed` of `mme-eval sheet` and of the bootstrap |

The order of the rows depends on the number of workers; the values do not. Metadata completed from OpenAlex can change from one day to the
next (`--offline` turns it off), and an open-access copy can appear or go.

---

## 10 · Where the papers come from

**What is downloaded:**
- `mme-web` downloads only legal open copies: open-access publishers, repositories, preprint servers, and
  publisher APIs for which you hold a key.
- Each PDF is saved with a sidecar file recording its source, URL, licence and retrieval date. robots.txt and rate
  limits are respected.

**The papers behind a result** (`mme-web pdfs SelectingTopMaterial/results/values.csv --top 20`):
- **What:** the PDF of every paper behind the 20 best materials, in `source_pdfs/` of the database: copied when it is
  still there, downloaded again from the legal sources when it was deleted. “Delete the extracted PDFs…” leaves it alone.
- **`source_pdfs.csv`:** one line per paper: found or not, its address, and `same_file`, whether it is the very file the
  values were read from. Another version of a paper can have other pages.
- **Before you publish:** open each of them and check the value and its material.

**How much was reached** (`mme-web coverage`, or **Coverage…** in the Web scraping window):
- **By job:** for each job file, the papers found, screened, proposed, downloaded (with the share of those
  proposed), left without a legal copy, and extracted, with the activation energies its database holds.
- **By publisher:** the same counts, every job together. A publisher whose proposed papers were seldom downloaded
  is under-represented in the corpus, which is worth stating in an article's limitations.
- **Where:** `WebScraping/coverage/`: `coverage.md` (both tables, ready to quote), `coverage_by_family.csv` and
  `coverage_by_publisher.csv`.
- **Safety:** the ledgers are read, never changed.

**What is evaluated:**
- By default the papers to annotate are drawn only among the web papers whose legal source is recorded, and your own
  PDFs: a paper with no such record, or recorded as coming from a shadow library, is not drawn (`--all-papers` draws
  from every paper).

---

## 11 · Every command at a glance

| Command | What it does | make |
|---|---|---|
| `mme` | every command in one: `mme help`, `mme commands`, `mme <part> …` | `make help`, `make manual`, `make commands` |
| `mme-gui` | the main window | `make gui` |
| `mme-local` | read your PDFs into a database | `make local`, `local-gui`, `local-rebuild`, `local-cathode`, `local-anode` |
| `mme-dois` | collect the DOIs of the job's keywords | `make doi` |
| `mme-web` | search, review, download, extract | `make web`, `web-check`, `web-fetch`, `web-extract`, `web-dois`, `web-gui`, `web-cathode`, `web-anode` |
| `mme-rank` | rank by activation energy or ionic conductivity | `make rank`, `rank-gui`, `rank-cathode`, `rank-anode` |
| `mme-classify` | sort by crystal-structure type and family | `make classify`, `classify-gui` |
| `mme-ml-export` | a dataset for machine learning, into `Ready for ML/` | `make ml-export`, `ml-gui` |
| `mme-eval` | `sheet`, `score`, `agree`, `benchmark`, `gold`, `reference` | `make eval-sheet`, `eval-score`, `eval-agree`, `eval-reference` |
| (source folder) | install, tests, docs | `make install`, `install-locked`, `lock`, `test`, `demo`, `dictionary`, `commands`, `clean`, `version` |

Every option of each: [COMMANDS.md](COMMANDS.md).

---

## 12 · Troubleshooting

| Problem | What to do |
|---|---|
| `command not found: mme-…` | enter the virtual environment: `source .venv/bin/activate`; on Windows, write `.venv\Scripts\mme-…`, from the folder that holds `.venv` |
| “Running scripts is disabled on this system” (Windows) | there is nothing to activate: write `.venv\Scripts\` before the command |
| “No extraction without it: the English language model could not be downloaded” | connect to the internet and start again; on a computer that stays offline, put the file the message names in the folder it names |
| Scanned PDFs give nothing | the first scanned page needs the internet, once (4 MB): start again connected, or install Tesseract |
| A window does not open | install Tk (§ 2); every part also runs in the terminal |
| A small window with the program's name says “Please wait” | the program is busy with the step it names; it goes away by itself when that is done |
| “Nothing new to extract”, and a PDF is damaged or incomplete | every other PDF is already in the database; one the web part downloaded is deleted by itself, and the next download looks for a good copy; delete or replace one of your own |
| A small window says “Stopping — saving the work” | you pressed Stop (or Ctrl-C): what was finished is being saved; wait until it goes away, a large database can take a minute |
| The web search finds few papers | `mme-web run --check`; add API keys where you have them (see `mme/web/averageScrap/README.md`) |
| "The database … was written by an earlier version" | answer the question it asks: bring it up to date, or `--rebuild` |
| A value looks wrong | its `sentence` and `page` show where it was read; `basis` shows what was assumed |
| Stop a long run | Ctrl-C or the window's Stop: what is done is kept, and the next run goes on from there |
| The program stopped with an error | the full report is in `~/MoukhlijMatExtract/logs/crash_<date>.log` (the message says where); send that file with your report. It holds the version, the command, the Python and system, and the traceback, never a key |

### Environment variables

Settings the commands read from the environment (none is needed for normal use):

| Variable | Effect |
|---|---|
| `MME_EMAIL` | the contact e-mail sent to the open indexes (Unpaywall needs one); set in **API keys…**, saved in `~/MoukhlijMatExtract/.env` |
| `MME_OFFLINE` | `1`: no network lookup of a paper's title, authors, journal and license (what `--offline` does) |
| `MME_NO_NET_WAIT` | `1`: a web request does not wait for the internet to come back; it fails at once |
| `TESSERACT_CMD` | the full path of the Tesseract program, when you have it and it is not found on the `PATH` |
| `MME_AS_COMMAND` | `1`: the help shows the `mme-*` command names (used to write `docs/COMMANDS.md`) |
