# Crystal and Structure Classification — Part 3

A part of [MoukhlijMatExtract (MME)](../../README.md) · Author: Younes Moukhlij

Sorts the materials of both databases two ways and writes **one database per class**: by **known
crystal family** (NASICON, garnet, argyrodite, …) and by **structure family** (oxide, sulfide,
halide, …). Every material is in one structure family; a material of none of the known crystal
families says so (`no known crystal family`, with why and its composition type) instead of being
put in a made-up class. Each row says how its classes were decided.

| | |
|---|---|
| **Input** | the databases `LocalExtraction/local_output/` and `WebScraping/web_output/` (whichever exist) |
| **Output** | `crystal_structure/`, `structure_families/`, `all_materials.csv` and `material_links.csv`, in `~/MoukhlijMatExtract/Classification/` |
| **Uses** | the chemistry of [LocalExtraction](../LocalExtraction/README.md) (`chemistry.py`): keep the two folders side by side |

| Folder | Classified by | Classes |
|---|---|---|
| `crystal_structure/` | the known crystal family the material belongs to | the families of the solid electrolytes, the cathodes and the anodes (see [The families](#the-families)) — garnet, NASICON, LISICON, argyrodite, LGPS-type, Li3MX6-type, beta-alumina, layered, spinel, olivine, Wadsley-Roth … — and the two states of no crystal structure, amorphous and glass-ceramic. A type named after a compound that is none of them (UCl3-type) is no family, nor is a composition type (`A3MX6 halide`) |
| `structure_families/` | the family of compounds, after its anions | oxide, sulfide, selenide, halide, oxyhalide, nitride, phosphide, hydride, element_or_alloy |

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

```bash
python -m Classification                                   # both databases
python -m Classification --source WebScraping/web_output   # one database only
python -m Classification --out some/folder                 # write somewhere else
python -m Classification gui                               # the window (see below)
python -m Classification --materials-project              # and the Materials Project check (see below)
```

Run it again after an extraction: the two class folders are written anew (a class left with no
material disappears). The databases it reads are never changed.

### The ranking and the ML datasets take its families

The extraction knows the crystal family of some materials only: the ones a paper names, or the
ones whose composition leaves no doubt. The classification gives every material its families,
from its papers, its composition, its analogues and the Materials Project check. It writes
`material_links.csv`: one line per material of each database, keyed by the database, the paper
and the material's id, with its crystal family, its chemical family and its nature. The parts
after it read that file:

- **4 · Ranking** shows each material's crystal family (the `crystal family` column of the
  window; `crystal_family` and `chemical_family` in the files). It can rank one family only
  (“Crystal family” in the window, `--family garnet` in the command).
- **5 · ML datasets** fills `crystal_structure` and `structure_family` of a whole database's
  values from it, so the `group` column of a dataset is the crystal family. The class folders
  already carry them.

Both say when there is no classification yet, or when a database was extracted again after it.
Then run the classification again. A material it has not seen is shown as
`not classified (run 3 · Classification)`. A ranking made after a new classification is a new
ranking: its fingerprint holds the time of the classification.

The keys of the structure databases (Materials Project, MPDS, ICSD) are typed in **API keys…**
of this window. They are saved in the same `~/MoukhlijMatExtract/.env` as the keys of
2 · Web scraping, whose other keys are kept.

## What it writes

```
Classification/
├── all_materials.csv              every material with its two classes and why
├── material_links.csv             each material of each database (database, paper, material id) with its
│                                  classes: what 4 · Ranking and 5 · ML datasets read (see below)
├── materials_project.csv          the Materials Project check, when it was run (see below)
├── structures/                    your own CIF files, one folder per database (see below)
├── crystal_structure/
│   ├── summary.csv                one line per class: materials, papers, activation energies, lowest Ea —
│   │                              and the bulk, grain-boundary and total activation energies apart
│   ├── activation_energy_by_component.csv   per class, mobile ion and component: count, lowest (whose), median, highest
│   ├── crystal_structure.xlsx     the summary, the activation energies by component and one sheet per class
│   ├── NASICON/
│   │   ├── materials.csv                 its materials, lowest activation energy first
│   │   ├── activation_energy.csv         every activation energy of them (with `database`, `crystal_structure`, `structure_family`)
│   │   ├── ionic_conductivity.csv        every ionic conductivity of them
│   │   ├── electronic_conductivity.csv   every electronic conductivity of them
│   │   ├── diffusion_coefficient.csv     every diffusion coefficient of them
│   │   ├── properties.csv                every value of them, of any property
│   │   ├── papers.csv                    the papers they come from
│   │   ├── Na/                           its Na+ values alone — the same files, of the values of Na+ only
│   │   │   ├── bulk/                     sub-class: Na+ NASICON for bulk transport — the same files, bulk values only
│   │   │   ├── grain_boundary/           sub-class: Na+ NASICON for grain-boundary transport
│   │   │   └── total/                    sub-class: Na+ NASICON for the transport of the whole sample
│   │   └── Li/   K/   …                  every other mobile ion its values are of (the same files and sub-classes)
│   └── garnet/   argyrodite/   thio-LISICON/   amorphous/   ...   (the same files; known families only)
└── structure_families/
    ├── summary.csv   structure_families.xlsx
    └── oxide/   sulfide/   halide/   oxyhalide/   ...   (the same files)
```

A class folder has the shape of the databases it was read from, so the ranking reads it too —
the best garnets, the best sulfides:

```bash
python -m SelectingTopMaterial --source Classification/crystal_structure/garnet --out garnet_ranking
```

`materials.csv` has one line per material (one composition, whatever the spelling or the paper):
its two classes and their `*_basis`, what its papers state (`structure_types_stated`, crystal
systems, polymorphs, space groups), how many papers and from which database, its activation
energies (count, min, median, max) — and the lowest bulk, grain-boundary and total one apart
(`Ea_bulk_min_eV`, `Ea_grain_boundary_min_eV`, `Ea_total_min_eV`, with their counts) — and its
highest ionic conductivity — and `mobile_ions`, the conducting ions its values are of, the most values first
(`Li+`, or `Ag+ | Li+` for AgI, whose papers also give one Li+ value; `no transport value of a conducting
ion` for a material with none, or only values of electrons). Its `papers` column is followed by `articles`, the titles of those papers;
every table of values in a class folder has the article's `title` after `paper_id`.

## Bulk, grain boundary, total

An activation energy describes ion transport inside the grains (**bulk**), across the boundaries
between them (**grain boundary**), or through the whole sample (**total**, what a pellet's impedance
gives when its parts are not separated); the extraction records which in `transport_component`, for
the conductivities and diffusion coefficients too.

**Each mobile ion of a class apart, then three sub-classes**, one per component:

```
crystal structures:                                structure families:
                      ├─ bulk                                          ├─ bulk
    NASICON ── Na+ ───┼─ grain boundary            oxide ── Li+ ───────┼─ grain boundary
           │          └─ total                          │              └─ total
           └── Li+ ── …                                 └── Na+ ── …
```

A class folder holds every value of the class, of every ion. Inside it, one folder per mobile ion its values
are of — `NASICON/Na/`, `NASICON/Li/` (`Li`, `Na`, `K`, `Mg2`, `H`, `O2-`, …) — is a database of the class's
values of that ion alone: its materials with their values of that ion (`materials.csv`), the tables of values,
`properties.csv` (the other properties of these materials, and the transport values found in that ion's
tables) and the papers. A Li+ NASICON and a Na+ one are never in one sub-class. A value no conducting ion
carries (electrons, Co) is in no ion folder; a database of an earlier version, which does not record the ion,
is read as Li+ (as the ranking reads it). The summary gives each class's ions: `mobile_ions` (`Na+ 40 | Li+
6`, materials per ion).

Inside each ion's folder, a sub-class is a folder per component — `NASICON/Na/bulk/`,
`NASICON/Na/grain_boundary/`, `NASICON/Na/total/` (and `surface/` for an ion with a surface value) — and a
database of its own: the values of that component only (its activation energies, ionic and
electronic conductivities and diffusion coefficients), the materials they are of (`materials.csv`,
with `transport_component`, their values of that component and the papers that report them) and
those papers. An ion of a class with no value of a component still has that sub-class, empty: its tables have
their headers and no row, and `activation_energy_by_component.csv` says `no grain-boundary activation
energy reported`. (A database of an earlier version, which does not record the component, gives
empty sub-classes.) The terminal shows the tree:

```
    NASICON                        46 materials    33 Ea    41 papers
      Na+
        ├─ bulk                     8 materials    14 Ea  lowest 0.1275 eV (Na3.7Mg0.15Zr1.45Sc0.4Si2PO12)
        ├─ grain-boundary           0 materials     0 Ea  no activation energy
        └─ total                    9 materials    19 Ea  lowest 0.1 eV (Na3Zr2Si2PO12)
      Li+
        ├─ …
```

Being databases too, an ion's folder and its sub-classes can be ranked on their own:

```bash
python -m SelectingTopMaterial --source Classification/crystal_structure/NASICON/Na --out nasicon_na
python -m SelectingTopMaterial --source Classification/crystal_structure/NASICON/Na/bulk --out nasicon_na_bulk
```

The window's tree (below) shows each class with its components over every ion; the folders and
`activation_energy_by_component.csv` keep the ions apart.

Each class's activation energies are also counted and compared per component:

| File | What |
|---|---|
| `summary.csv` (each axis) | per class: `n_Ea_bulk`, `Ea_bulk_min_eV`, `Ea_bulk_min_material`, `Ea_bulk_median_eV`, and the same for `grain_boundary` and `total` (`no … value reported` when the class has none) |
| `activation_energy_by_component.csv` (each axis) | every class with its sub-classes under it — NASICON Na+ bulk, NASICON Na+ grain boundary, NASICON Na+ total, NASICON Li+ bulk, … , one line each (`mobile_ion`, `component`): `n_values`, `n_materials`, `min_eV`, `min_material`, `median_eV`, `max_eV`, `n_component_stated` / `n_component_assumed`, and the sub-class's `folder` |
| `materials.csv` (each class), `all_materials.csv` | per material: `n_Ea_bulk`, `Ea_bulk_min_eV`, … |

**Stated or assumed.** Few papers say in so many words which component a value is; when the sentence
does not, the extraction gives the likeliest one and says why in its `basis` ("assumed (simulated in
a bulk cell)", "assumed (measured on a pellet: …)"). `n_component_stated` counts the values whose
component the paper itself states; the window can count only those.

## By property, and by mobile ion

The same click (*▶ Classify everything*, the window's first tab *By property*) then sorts every family into
branches, one table each, never two quantities nor two ions mixed:

```
family ▸ property ▸ mobile ion ▸ type ▸ origin
garnet ▸ activation energy ▸ Li+ ▸ bulk ▸ experimental
garnet ▸ activation energy ▸ Na+ ▸ bulk ▸ experimental
```

- **Property**: activation energy, ionic conductivity, diffusion coefficient, electronic conductivity.
- **Mobile ion**: the conducting ion each value is of (its `mobile_ion`: Li+, Na+, K+, Ag+, Cu+, Mg2+, Zn2+, Ca2+,
  Al3+, Cs+, Rb+, H+, O2-, F-): a Li+ garnet and a Na+ one are in branches of their own. A value no conducting ion
  carries (electrons, an element such as Co) is in no branch. The electronic conductivities, which electrons carry by
  definition, are the exception: all under `electron`, never split by ion.
- **Type**: bulk, grain boundary, total. **Origin**: experimental, simulation.
- **Quality**: the defaults of the ML datasets (the papers' own results, flagged values left out, Arrhenius
  activation energies only, conductivities and diffusion coefficients at room temperature, the checks by hand).

Each branch is a folder, `by_property/<axis>/<family>/<property>/<ion>/<type>/<origin>/` (`<ion>`: `Li`, `Na`,
`Mg2`, `O2-` …, `electron` for the electronic conductivity), with `dataset.csv` (one row per material) and `values.csv` (every value, its sentence and page).
`by_property/tree.csv` lists the branches with their counts and range (its column `mobile_ion`), and
`by_property/README.md` shows them as a tree. A branch no value reaches is not written.

## The window

```bash
python -m Classification gui        # or: make classify-gui
```

It classifies the databases when it opens — and writes the class folders, as the command does
(untick *write the class folders* to only look; `--no-write` from the terminal).

- **Two tabs**, *Crystal structures* and *Structure families*, each a **tree of the classes and
  their sub-classes**: NASICON, and under it *bulk*, *grain boundary* and *total* — every class has
  the three. Each line gives its materials, papers and activation energies, the lowest (and whose),
  the median, the highest, and how many of them the paper states the component of (— where there is
  none). Click ▸ to open or close a class, *Open / Close every class* for all of them; click a
  heading to sort the classes by it.
- **Select a class** to list its materials below; **select a sub-class** (NASICON → bulk) to list the
  materials of that class with a bulk activation energy, the lowest bulk value first.
- **Classes: side by side** shows instead one line per class with the bulk, grain-boundary and total
  values in columns next to each other.
- The **materials** list shows each one with its mobile ions, its lowest bulk, grain-boundary and total value,
  how its structure is known and its highest ionic conductivity. *Find a material* narrows the list.
- **Double-click a material** for every activation energy of it: the value, the component and
  whether the paper states it or it was assumed, measured or computed, the paper's own result or a
  cited one, where in which paper it was read, and the sentence.
- **Which activation energies count**: measured and computed, or one of them; the papers' own
  results only (not the values they cite); only those whose component the paper states. Every
  number of the window follows the choice; the files written are those of the command (all values).
- **📋 Summary…** shows the share of each family as a ring: one for the crystal families, one for the
  structure families. Each family has its own colour, its number of materials and its percentage, the
  papers they come from and its lowest activation energy (and whose). Past eight families, the smaller
  ones are summed up as *Other families*; the materials of no known crystal family are a grey slice of
  their own.
- **🔎 Materials Project check** opens a small window: the checks done before (when, how many materials,
  how each stands beside the classification, the parent compound, the database, the structure type) and
  the button that starts a check — Materials Project, then your CIF files, ICSD, MPDS and COD (see below).
- **Databases**: the two extractions' folders, ticked when they exist; *Add a database…* for
  another one (a class folder of an earlier run too).

## How a class is decided

**Crystal structure**, in this order — the first that answers decides, and `crystal_structure_basis`
says which:

1. **The composition**, where it leaves no doubt: Li7La3Zr2O12 and its doped variants are garnets,
   Li6PS5X argyrodites, A(1+x)M2(PO4)3 NASICONs, Ca3Al2(SiO4)3 and Mg3Al2(SiO4)3 garnets (a silicate
   is a NASICON only with alkali in it: Na4Zr2(SiO4)3) … (the rule the extraction itself uses,
   `LocalExtraction/chemistry.py`, `structure_family`). Basis: `known for this composition`. It also
   knows Li10GeP2S12 (LGPS-type), Na3PS4 and Na3SbS4 (Na3PS4-type), NaAl11O17 and the Mg-stabilised
   beta''-aluminas, La9.33Si6O26 and Ca5(PO4)3F (apatite), La2Zr2O7 and Gd2Ti2O7 (pyrochlore — not
   La2Ti2O7, a layered perovskite, nor Y2Zr2O7, a disordered fluorite), doped CeO2, stabilised ZrO2 and
   δ-Bi2O3 (fluorite), LaF3 (tysonite), CaF2 and BaF2 and their solid solutions (fluorite), TiNb2O7 and
   Ti2Nb10O29 (Wadsley-Roth), Mo6S8 (Chevrel), A(x)M[M'(CN)6] (Prussian blue analogue).
2. **A composition series** taken at its nominal value: Li1+xTi2-xAlx(PO4)3 at x = 0.25 is a NASICON.
3. **What its papers state** ("NASICON-type", "the garnet LLZO"): the type stated by the most
   papers, if at least a third of the material's papers state it. Basis: `stated by 1 of the 3 paper(s)`.
4. **A glassy state** (glass, amorphous, glass-ceramic), if most of its papers state it: a glassy
   sample in one paper does not make the material a glass.
5. **The family of its composition type**: a lithium-rich A3–4MX4 orthooxide (Li3PO4, Li4SiO4)
   is LISICON, its sulfide (Li3PS4, Li4GeS4) thio-LISICON, a lithium halide A2–4MX6 (Li3YCl6,
   Li3InCl6, Li2ZrCl6, Li3-xEr1-xZrxCl6) Li3MX6-type, an oxide ABO3 of large A cations (La, Pr, Nd, Ca, Sr,
   Ba, K, Na, with Li beside them) whose sites and charges balance a perovskite (Li3xLa2/3-xTiO3, La0.56TiO3,
   Na0.25La0.25NbO3, Ba0.98Li0.02TiO2.99; not CaNb2O6, a columbite, nor Li2La2Ti3O10, layered) — a halide may be made amorphous, so this comes
   after what the papers state. Basis: `inferred: the family of its composition type …`. ("Layered", said of a Li3MX6 halide, describes the stacking of its anions,
   not the family of the layered oxides, and is not taken for one.)
6. **A family or a state stated by fewer of its papers** than in steps 3 and 4. Basis: `stated by only 1 of the 13 paper(s)`.
7. **Its analogues** — the doped or substituted variants of a material classified by steps 1–5:
   the same family and stoichiometry (A, M and X per formula unit within 15%), the same anions and
   mobile cations, the same polyanion centres (P, Si, Ge, …), a main framework cation in common and
   as many large (rare earths, alkaline earths) and small framework cations per anion, within 15% —
   when at least two thirds of them agree on a family. A state (amorphous, glass-ceramic) is never
   handed on. Basis: `inferred: the type of its analogues …`. So a doped spinel is a spinel, but
   ZrO2 is not a NASICON like a zirconium phosphate, nor DyGaO3 (one large cation for one small) a
   garnet like Gd3Ga5O12 (three for five).
8. **Otherwise: `no known crystal family`.** Its basis says why — none of the known families is
   stated by its papers, known for its composition or shared by its analogues — what it is (its
   composition type, an element, an intermetallic, a mixture whose shares are open), and a type named
   after a compound that is none of the families (`UCl3-type`). It is in no
   folder of `crystal_structure/`, and in its folder of `structure_families/`. Its composition type
   (`A3MX6 halide`: the formula it shares with its kind, A the mobile cations, M the other cations,
   X the anions) is the column `composition_type` of every material.

Where the papers disagree with the class, the basis says so ("…; the papers also state perovskite").
To keep only the classes the papers or the compositions establish, drop the rows whose basis
starts with `inferred`.

**Structure family**: always from the composition, after its anions (`compound_class` in
`LocalExtraction/chemistry.py`), then grouped:

| Family | Compounds |
|---|---|
| oxide | oxides, phosphates, silicates, borates, sulfates, carbonates, oxynitrides (LiPON) |
| sulfide | sulfides, thiophosphates (Li6PS5Cl, Li10GeP2S12, Li3PS4) |
| selenide | selenides, selenophosphates |
| halide | chlorides, bromides, iodides, fluorides, mixed halides (Li3YCl6, Li3InCl6) |
| oxyhalide | oxygen and a halogen as anions (Li3OCl, LiNbOCl4) |
| nitride | nitrides |
| phosphide | phosphides, arsenides (Li3P, Li8SiP4) |
| hydride | hydrides, borohydrides, closo-borates (LiBH4, Na2B12H12) |
| element_or_alloy | no anion: metals and alloys |

The kind of compound is kept in `compound_class` (thiophosphate, chloride, phosphate, …).

## The families

The crystal families are those of the materials of solid-state batteries — of the solid electrolytes,
the cathodes and the anodes — so that whoever works on one of them finds its materials in one folder.
What papers call each (folded: case, spaces and hyphens aside) is in `_TYPES` of `classify.py`; what
each is a material of in `FAMILY_USES`; the reference structures the check compares with in `REFERENCES`
of `materials_project.py`.

| Family | Used as | Examples (and the references of the check) |
|---|---|---|
| garnet | electrolyte | Li7La3Zr2O12, Li6.4La3Zr1.4Ta0.6O12 |
| NASICON | electrolyte, cathode, anode | Li1.3Al0.3Ti1.7(PO4)3, Na3Zr2Si2PO12, Na3V2(PO4)3, LiTi2(PO4)3 |
| LISICON, thio-LISICON | electrolyte | Li14ZnGe4O16, Li3PO4; Li3PS4, Li4GeS4 |
| argyrodite | electrolyte | Li6PS5Cl |
| LGPS-type | electrolyte | Li10GeP2S12, Li10SnP2S12, Li9.54Si1.74P1.44S11.7Cl0.3 |
| Na3PS4-type | electrolyte | Na3PS4, Na3SbS4, Na2.88Sb0.88W0.12S4 |
| Li3MX6-type | electrolyte | Li3YCl6, Li3InCl6, Li3ErCl6, Li2ZrCl6 (trigonal or monoclinic) |
| beta-alumina | electrolyte | NaAl11O17, Na1.67Mg0.67Al10.33O17 (β and β″) |
| Li3N-type | electrolyte | Li3N |
| perovskite, anti-perovskite | electrolyte (perovskite also anode) | Li0.33La0.56TiO3, La0.9Sr0.1Ga0.8Mg0.2O2.85; Li3OCl |
| pyrochlore, apatite, melilite, brownmillerite, Ruddlesden-Popper | electrolyte (oxide-ion, proton) | La2Zr2O7; La9.33Si6O26; LaSrGa3O7; Ba2In2O5; La2NiO4 |
| fluorite, tysonite | electrolyte (oxide-ion, fluoride-ion) | Ce0.8Gd0.2O1.9, 8YSZ, Er0.2Bi0.8O1.5, BaF2; LaF3 |
| layered | cathode, anode | LiCoO2, NMC, Li2MnO3, NaxCoO2 (P2, O3); TiS2, MoS2 |
| spinel | cathode, anode | LiMn2O4, LiNi0.5Mn1.5O4; Li4Ti5O12 |
| olivine, tavorite, alluaudite | cathode | LiFePO4; LiFeSO4F, LiVPO4F; NaCdIn2(PO4)3 |
| Prussian blue analogue | cathode, anode | Na2MnFe(CN)6, KFe2(CN)6 (by composition and papers: no reference in Materials Project) |
| hollandite, Chevrel, pyrite | cathode | α-MnO2; Mo6S8; FeS2 |
| rock-salt | cathode, anode | disordered rock-salt Li-excess oxides, NiO |
| rutile, anatase, Wadsley-Roth, corundum, diamond | anode | TiO2; TiO2; TiNb2O7, Nb12WO33; Fe2O3; Si (diamond: by papers only) |
| wurtzite, zinc-blende | — | ZnO; ZnS |

## The Materials Project check, and the other structure databases

The classes above come from the papers and the compositions. The check looks up each material's
**measured** structure and gives it the family that structure has:

```bash
python -m Classification --materials-project    # or the window's 🔎 Materials Project check
```

It needs a Materials Project key (free, from your account there) as `MP_API_KEY` in
`~/MoukhlijMatExtract/.env` — saved in the Ranking window or among the API keys of the Web scraping window.

**Where it looks, in this order** — the first that has the material answers:

1. **Materials Project**: the material's own entry (a plain, whole-number formula), else its **parent
   compound** for a doped or non-stoichiometric composition: each dopant set aside to the main element of
   its site, then the nearest observed compound of the elements left (Li6.4La3Zr1.4Ta0.6O12 → Li7La3Zr2O12;
   Li1.3Al0.3Ti1.7(PO4)3 → LiTi2(PO4)3). The anions and the mobile ions are never brought down to one
   (Li3OCl is not Li2O), a formula with hydrogen has no parent, and the parent may differ by 15 % per element
   at most (30 % for the mobile ions). A dopant of another charge is set in its parent charge-balanced too:
   Gd³⁺ in CeO2 leaves oxygen vacancies, so Ce0.8Gd0.2O1.9 is measured on CeO2, not on the reduced Ce11O20;
   the nearest of the plain and the balanced parents wins.
   A **series** (Li3+xGexP1-xO4) is looked up by its two end members — x = 0 and where a share first falls
   to nothing (Li3PO4 and Li4GeO4) — each as a composition of its own; it is of their family when both are of
   the same one (`parent`: *Li3PO4 (x = 0) and Li4GeO4 (x = 1)*), and *a series whose end members are of
   different families* when they are not (Ba1-xLaxF2+x: fluorite BaF2, tysonite LaF3).
2. **Your CIF files** in `Classification/structures/`: CIF files you exported from a database your
   institution has a licence for, one folder per database (`ICSD/`, `SpringerMaterials/`, `Pearson/` …).
   SpringerMaterials has no programming interface: its structures come in this way. *Your CIF files…* in the
   window opens the folder.
3. **ICSD**, through its API: an ICSD licence and the API agreement FIZ Karlsruhe concludes for it
   (`ICSD_LOGIN`, `ICSD_PASSWORD`). A CIF file is fetched only for the nearest entries.
4. **MPDS** — the Pauling File, the data of Pearson's Crystal Data — with the key of a subscription
   (`MPDS_API_KEY`).
5. **COD**, the Crystallography Open Database, free, through OPTIMADE.

A database without its key, licence or files is not asked; one that does not answer is said in the log and
left for the rest of the check. The window says which are asked and what the others need.

- **Measured only**: a Materials Project entry counts only when it was matched to an experimental (ICSD)
  structure; the other databases hold measured structures. A computed structure alone is no evidence.
- **Compared**: the structure against the reference structures of each family (Li7La3Zr2O12 for
  garnet, LiZr2(PO4)3 for NASICON, Li6PS5Cl for argyrodite, Li3PO4 for LISICON …, each pinned by its
  formula and space group), with pymatgen's StructureMatcher, on the arrangement of the sites: the mobile
  cations, the framework cations by their coordination, the anions — so LaAlO3 is a perovskite like
  SrTiO3. A site shared by several elements is read as the one that fills most of it. A family is given
  only when the structure matches one; observed polymorphs of another family within 0.03 eV/atom make it
  *ambiguous*.
- **Named**: the structure type keeps the database's own name (MPDS prototype, ICSD structure type, a CIF
  file's); a structure of none of the families gets the AFLOW prototype it matches, offline (Corundum,
  Ilmenite, the CsCl type B2 …). The name never gives a family.

**What it changes.** A material its papers and its composition give **no family** is classified with the
family found (its basis says *observed structure: … in …*), so it goes into its class folders, the ranking
of a class and the ML export; a doped variant of it takes it as it takes any family of its analogues. A
family the papers give is **never replaced** — a *differs* line says where the two disagree. After a check
that found such families, the window and `--materials-project` classify again by themselves.

Six columns go beside `crystal_structure` in `all_materials.csv`, and stay there when you classify again:

| Column | |
|---|---|
| `mp_family` | the family of its measured structure ("" when none) |
| `mp_check` | `agrees`, `differs: check it`, `found by the structure databases only`, or why there is nothing to compare: not looked up, no observed structure, of none of the families, polymorphs of several families |
| `mp_id` | the entry (`materials_project.csv` has its link and its database) |
| `mp_space_group` | its space group |
| `icsd_ids` | the ICSD structures a Materials Project entry was matched to |
| `mp_structure_type` | the name of its structure type |

`materials_project.csv` has a line per material with also the reference it matched (`mp_like`), the rival
polymorphs, the compound whose structure was used (`parent`) and its database (`source`). The answers are
cached (`.materials_project_cache.json.gz`, 180 days): a check again asks only for what is new.

On the web database (4,918 materials, Materials Project alone): 543 materials have a family in a measured
structure — 171 from their own entry, 372 from their parent compound, which agrees with the classification
for all 337 that have one. Classifying again with them, 73 materials of no family take theirs and 23 more
follow as their analogues; 2 families inferred from analogues are corrected (LiScGeO4: olivine, not spinel).
1,066 structures are of none of the families, 230 of them named by their AFLOW prototype; 2,170 materials
cannot be looked up (a formula with x, a name, no measured compound near enough). Read a *differs* line
before trusting either side.

## The nature of a material

`nature` says what kind of solid it is, and `nature_basis` how that is known:

| `nature` | when |
|---|---|
| crystalline | a crystal family, a crystal system or space group its papers state, or a measured structure found by the check |
| amorphous or glass, glass-ceramic | as its papers state |
| metal or alloy | an element or an intermetallic |
| hybrid organic-inorganic or molecular | carbon and hydrogen in its composition |
| solid-solution series | a formula with open shares (Li3+xGexP1-xO4, xLi2S-(100-x)P2S5) |
| mixture of compounds | a formula joining compounds (Li4SiO4-Li3PO4, 30Li2O-20TiO2-20MnO-30P2O5) |
| not known | none of these |

## Tests

```bash
python -m pytest core/Classification      # from the root of the source code
```

They run on small made-up databases in a temporary folder and never read or write the project's
own databases.
