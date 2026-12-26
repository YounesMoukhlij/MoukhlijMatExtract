# SelectingTopMaterial — Part 4

A part of [MoukhlijMatExtract (MME)](../../README.md) · Author: Younes Moukhlij

Reads the activation energies MoukhlijMatExtract extracted and ranks the materials by them — or, with
`--rank-by ionic-conductivity` (*Rank by* in the window), by their ionic conductivity at room temperature
([below](#ranking-by-ionic-conductivity)).

| | |
|---|---|
| **Input** | `activation_energy.csv` and `papers.csv` of `LocalExtraction/local_output/` and `WebScraping/web_output/` (whichever exist) — or of any folder named with `--source`, such as a class of [Crystal and Structure Classification](../Classification/README.md) |
| **Output** | `SelectingTopMaterial/results/` — one ranking per mobile ion and transport component: `Li/bulk/`, `Li/grain_boundary/`, `Li/total/`, `Na/total/`, …, and `summary.csv` |
| **Command** | `python -m SelectingTopMaterial` (the window: `python -m SelectingTopMaterial gui`) |

| Activation energy | Class |
|---|---|
| Ea < 0.25 eV | **Superionic** |
| 0.25 ≤ Ea < 0.30 eV | **Performant** |
| 0.30 ≤ Ea < 0.40 eV | **Acceptable** |
| Ea ≥ 0.40 eV | Rejected |

Every limit is exclusive: a material at exactly 0.25 eV is Performant, one at exactly 0.40 eV is
Rejected.

It only reads the results folders (`LocalExtraction/local_output/`, `WebScraping/web_output/`) and writes into its
own `SelectingTopMaterial/results/`; it changes none of their files. It shares code with the other parts: the window
pieces, mobile ions and checks by hand of LocalExtraction, the families of Classification and the keys of WebScraping.

## Set up (once)

Install once, as the [main README](../../README.md#install) says (Tesseract included): `pip install moukhlijmatextract`,
or from the source code:

```bash
make install                 # .venv/, the packages, the project and the language model
source .venv/bin/activate    # in every new terminal (Windows: .venv\Scripts\activate)
```

Without `make`: `pip install -r requirements.txt`, `pip install -e .` and
`python -m spacy download en_core_web_sm`, inside a virtual environment.

## Run it

From the project folder, inside the venv:

```
python -m SelectingTopMaterial          # in the terminal
python -m SelectingTopMaterial gui      # in a window
```

It needs Python 3.11 or later and nothing beyond
what the project already installs; only the Excel workbook needs `openpyxl`, and the other files
are written without it.

**Each transport component is ranked on its own.** A bulk activation energy and a total one (bulk
and grain boundary together) are not the same quantity, so they are never compared: every material
is ranked once among the bulk values, once among the grain-boundary values and once among the total
values — each ranking with its own ranks and classes. A material with values of one component only
is in that ranking only.

**And each mobile ion apart.** A Li+ conductor is never compared with a Na+ one: each conducting ion
(Li+, Na+, K+, Ag+, Cu+, Mg2+, Zn2+, Ca2+, Al3+, Cs+, Rb+, H+, O2-, F-, the `mobile_ion` of each value)
has its own rankings, one per component. A material with values of two ions (AgI: Ag+, and one value
of Li+) is in the ranking of each, with the values of that ion only. A value no conducting ion carries
(`mobile_ion` electron, or an element such as Co) is in no ranking. `--ion Li+` ranks one ion only.

The terminal shows, for each ion and component, what was read, how many materials each class holds,
and the materials that pass, best first. Each ranking is written into a folder of its own:

```
SelectingTopMaterial/results/
├── Li/                ← the Li+ conductors
│   ├── bulk/          ← the ranking of their bulk activation energies
│   ├── grain_boundary/   ← … of their grain-boundary ones
│   └── total/         ← … of their total ones
├── Na/                ← the Na+ conductors: bulk/, grain_boundary/, total/
├── …                  ← every other ion with values (K, Ag, Mg2, H, O2-, …)
└── summary.csv        ← the ions and components side by side: how many materials, how many in each class, the best one and its article
```

A component or an ion the databases hold no value of has no folder (summary.csv says so), and a folder
left by an earlier ranking for it is taken away — so is `results/bulk/` of earlier versions, which
ranked every ion together. Another component a paper names (surface) gets a folder of its own too. The
classes are those of the criteria file for every ion: they were set for Li+ and Na+ conductors, and an
oxide-ion (O2-) or proton (H+) conductor, whose activation energies are higher, mostly falls in the
lower classes. In the window, *Show the rankings of the mobile ion* chooses the ion the tabs show. Each
folder holds:

| File | What it holds |
|---|---|
| `top_materials.csv` | The materials that pass (Superionic, Performant, Acceptable), lowest Ea first |
| `all_materials.csv` | Every material with its class, the rejected ones too |
| `values.csv` | Every activation energy behind them, with its own class, its paper, page and sentence |
| `selection.xlsx` | The three tables and the rule, in one workbook |
| `selection.json` | Everything, nested: each material with its values |
| `report.html` | The ranking as a page: a chart of every material against the limits, and a table where each material opens onto the values it stands on |

The window has the options below as fields: tick the results folders to read, choose the policy
and the filters, press *Rank*. It has a tab per component — *Bulk*, *Grain boundary*, *Total*, each
with its count — and a results card with a tile for each. Each material is a row with its class, Ea, range, values, papers
and checks; a double click shows every value behind it with its paper, page and sentence. With
*write the files* ticked it writes the files above, which open from its buttons. It ranks what the
folders hold as soon as it opens, and writes nothing until *Rank* is pressed. `gui --source DIR`,
`--out DIR` and `--criteria FILE` work as below.

## Ranking by ionic conductivity

```
python -m SelectingTopMaterial --rank-by ionic-conductivity
python -m SelectingTopMaterial --rank-by ionic-conductivity --stated-temperature-only
```

In the window: **Rank by** → *ionic conductivity at room temperature*. The conductivities are read from
`ionic_conductivity.csv` (in S/cm), the highest first, into the classes of
[criteria_conductivity.toml](criteria_conductivity.toml):

| Ionic conductivity | Class |
|---|---|
| σ ≥ 1×10⁻³ S/cm (1 mS/cm) | **Superionic** |
| 1×10⁻⁴ ≤ σ < 1×10⁻³ S/cm | **Performant** |
| 1×10⁻⁵ ≤ σ < 1×10⁻⁴ S/cm | **Acceptable** |
| σ < 1×10⁻⁵ S/cm | Rejected |

A value on a limit reaches it: 1×10⁻³ S/cm is Superionic.

- **Room temperature only.** A conductivity changes by orders of magnitude with temperature, so only those at
  20–30 °C take part: those given at 293–303 K, and those the paper says are at room temperature. The others
  (a value at 573 K) are left out and counted in the line of each folder.
- **A temperature assumed.** A conductivity a paper quotes without a temperature is taken to be at room
  temperature, and the material is marked `room temperature assumed (1 of 2 values)`. Such a value can be that
  of a high-temperature phase (Na2B12H12 conducts 0.1 S/cm above 530 K). In the web database, 70 % of the
  room-temperature conductivities are of this kind. `--stated-temperature-only` (*Only conductivities whose
  temperature the paper states* in the window) leaves them out.
- **On a log scale.** Conductivities span orders of magnitude: the median of a material's values is taken on
  a log scale (that of 2 and 4 mS/cm is 2.8 mS/cm), *borderline* means within 0.1 decade (about 26 %) of a
  limit, and the report draws them on a log axis. `optimistic` takes a material's highest value,
  `conservative` its lowest.
- **Its own files.** The ranking is written to `SelectingTopMaterial/results_ionic_conductivity/` (the same
  folders and files as above), so the ranking by activation energy in `results/` stays. Its columns are
  `ionic_conductivity_S_cm`, `sigma_min_S_cm`, `sigma_max_S_cm`, and `best_sigma_S_cm` in `summary.csv`.
- **What is of activation energies only:** `--kind` (the kind of energy) and `--domain` (the criteria of
  cathodes and anodes). A ranking by conductivity refuses the first; in the window they are greyed out.

## Which materials are ranked

The ranking is strict by default: only materials that hold the mobile ion, with 3 values or more from 2 papers or more, of
one kind of energy (`arrhenius`, unless `--kind` names another) or, for a conductivity, at a temperature the paper states.
`--all-values` (*Strict* unticked in the window) ranks every value in range.

## How a material gets its class

**One material, one composition.** The values are grouped by composition, so
`Li1.3Al0.3Ti1.7(PO4)3` and `Li1.3Ti1.7Al0.3(PO4)3` are the same material, in whatever paper
they appear. With `--by-phase`, the phases the database names are ranked apart:
`Li7La3Zr2O12 (cubic)` and `Li7La3Zr2O12 (tetragonal)`, `Li3PS4 (β-phase)` and `Li3PS4 (γ-phase)`.

**A composition the paper does not fully state.** Such a material is an entry of its own, marked in `checks`:

- `dopant amount not stated`: a doped sample named after its parent (`Ga-doped Li7La3Zr2O12`). It is never counted
  with the undoped compound. When the amount is written before the dopant (`12.5% Zr-doped LiTaSiO5`), it is part of
  the name, and there is no mark.
- `composition not stated (a series)`: `Li1+xAlxTi2-x(PO4)3` without its x. The entry covers several compositions.

`--stated-composition-only` (*Only definite compositions* in the window) leaves both out.

**One material, one Ea.** A material often has several activation energies. Which one stands for
it is the *policy*:

| Policy | The Ea of a material is |
|---|---|
| `consensus` (default) | the median of its values: one outlier does not decide |
| `optimistic` | its lowest reported value |
| `conservative` | its highest reported value |

**Each paper counts once.** When two results folders hold the same paper (an earlier copy of a
database; an article can be in `LocalExtraction/papers/` and fetched from the web too),
its values are taken from the first folder only. Papers are matched by DOI when `papers.csv` has
it, by file name otherwise. A value a paper repeats (abstract, then text) counts once.

**What is unsure is written, not hidden.** The `checks` column says `ok`, or what to look at
before trusting the class:

| Check | Meaning |
|---|---|
| `borderline (0.25 eV limit)` | The Ea is within 0.01 eV of a limit |
| `values disagree (Superionic to Rejected)` | The material's values fall on both sides of a limit; `class_of_values` gives the count in each class |
| `low confidence` | The mean extraction confidence of its values is below 0.5 |

A check never moves a material to another class.

## The columns

`top_materials.csv` and `all_materials.csv`:

| Column | Meaning |
|---|---|
| `rank` | 1 is the lowest activation energy |
| `material`, `class` | The material and the class its Ea earns |
| `activation_energy_eV` | The Ea that stands for the material (see the policy) |
| `Ea_min_eV`, `Ea_max_eV` | Its lowest and highest reported values |
| `n_values`, `n_papers` | How many values, from how many papers |
| `class_of_values` | How its values spread over the classes: `Superionic 2 \| Rejected 1` |
| `checks` | `ok`, or the checks above |
| `confidence` | Mean extraction confidence of its values |
| `structure`, `data_origin`, `transport_component`, `attribution`, `temperature` | What its values say of each; when they differ, each answer with its count: `simulation (2) \| experimental (1)` |
| `crystal_family`, `chemical_family` | The families 3 · Classification gave the material (garnet, NASICON, … and oxide, sulfide, …); `not classified (run 3 · Classification)` when there is no classification yet or the database changed after it |
| `papers` | The papers its values come from |
| `articles` | The titles of those papers, in the same order |
| `source_paper`, `source_title`, `source_page`, `source_sentence` | Where the reported value closest to its Ea was read: the paper, its title, the page and the sentence |

`values.csv` has one line per activation energy: the material it counts for, the value and its
own class, then the columns of the database (`reported_as`, structure, temperature, pressure,
origin, component, attribution, confidence, paper, title, DOI, year, page, source, sentence) and
the folder it was read from.

No cell is empty: what the database does not say is written `not reported`.

## Options

```
python -m SelectingTopMaterial --rank-by ionic-conductivity   by room-temperature conductivity (see above)
python -m SelectingTopMaterial --origin experimental     measured values only
python -m SelectingTopMaterial --origin simulation       computed values only
python -m SelectingTopMaterial --attribution this-work   the papers' own results, not what they cite
python -m SelectingTopMaterial --component bulk          one transport component only (bulk, grain_boundary, total)
python -m SelectingTopMaterial --ion Na+                 one mobile ion only (Li+, Na+, K+, …; Na is enough)
python -m SelectingTopMaterial --element Na              the sodium conductors
python -m SelectingTopMaterial --family garnet           one crystal family of 3 · Classification
python -m SelectingTopMaterial --min-confidence 0.5      leave out the least sure extractions
python -m SelectingTopMaterial --policy conservative     a material is as good as its worst value
python -m SelectingTopMaterial --by-phase                the phases of a composition apart
python -m SelectingTopMaterial --source WebScraping/web_output       one results folder (several: the most trusted first)
python -m SelectingTopMaterial --top 10 --open           the first ten, and the report in the browser
python -m SelectingTopMaterial --no-files                show the ranking, write nothing
python -m SelectingTopMaterial --out some/folder --format csv html
```

`--help` lists them all. The command ends with 0 when a ranking was written, 1 when there was
nothing to rank or a file could not be written, 2 when it was asked something it cannot do.

## Changing the rule

The classes are in [criteria.toml](criteria.toml), not in the code: the limits, the names, the
default policy and what the checks are held to. Edit that file, or keep it and write another:

```
python -m SelectingTopMaterial --criteria my_criteria.toml
```

Classes are listed best first with rising limits; a file that breaks that is refused with the
reason. Decimals are written with a point (`0.25`).

The classes of the ranking by conductivity are in [criteria_conductivity.toml](criteria_conductivity.toml):
`quantity = "ionic_conductivity"`, each class with an `above` limit in S/cm (best first, limits falling),
the room temperature range (`[temperature] room_temperature_C = [20, 30]`) and the borderline margin in
decades. A criteria file given with `--criteria` must rank by what `--rank-by` asks for.

## From Python

```python
from SelectingTopMaterial import PROJECT_ROOT, Criteria, Filters, discover, select_from_each

rankings = select_from_each(discover(PROJECT_ROOT), Criteria.load(), filters=Filters(origin="experimental"))
for component, ranking in rankings.items():          # "bulk", "grain_boundary", "total"
    for material in ranking.top:
        print(component, material.rank, material.material, material.energy_class.name, material.energy_eV)
```

## Tests

```
python -m pytest core/SelectingTopMaterial      # from the root of the source code
```

They run on small made-up databases in a temporary folder and never read or write the project's own results. The
window tests (`test_gui.py`) are skipped where there is no screen.

## The files

| File | Role |
|---|---|
| `criteria.toml`, `criteria.py` | The classes and their limits; which class an energy belongs to |
| `loader.py` | Reads `activation_energy.csv` and `papers.csv` of each results folder; each paper once |
| `selection.py` | Groups the values by material, picks the Ea of each, classes and ranks them |
| `models.py` | A value, a ranked material, the whole ranking |
| `console.py` | What the terminal shows |
| `exporters.py` | The CSV, Excel and JSON files |
| `html_report.py`, `report_template.html` | The report page |
| `palette.py` | The colours of the classes in the workbook and the report |
| `cli.py`, `__main__.py` | The command line |

## Limitations

- **The ranking is only as good as the extraction.** It sorts what parts 1 and 2 found, so a value
  tied to a wrong material is ranked as that material. The `checks` column shows where the values
  of a material disagree, and every value keeps its paper, page and sentence: read those of any
  material you rely on. An activation energy is also a default-filled row (see
  [No open answer for an activation energy](../LocalExtraction/README.md#no-open-answer)): a computed
  and a measured barrier of one material are both in its group unless you filter with `--origin`.
