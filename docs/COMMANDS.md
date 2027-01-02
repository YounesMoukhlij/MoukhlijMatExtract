# MoukhlijMatExtract — command reference

Every command of the project with all of its options, as each prints them with `--help`.
Written by `mme commands --markdown --output docs/COMMANDS.md` (or `make commands`): do not edit it by
hand. How to use the commands, in order: [MANUAL.md](MANUAL.md).

| Command | Same as | make | What it does | In the windows |
|---|---|---|---|---|
| [`mme`](#mme) | `python -m mme.app.commands` | `make help` | every command in one: mme help, mme commands, mme <part> … | ☰ Manual › Commands |
| [`mme-gui`](#mme-gui) | `python -m mme.app` | `make gui` | opens the main window: one button per part | the main window itself |
| [`mme-local`](#mme-local) | `python -m mme.extraction extract` | `make local` | reads your PDFs into a database | 1 · Local extraction › Start extraction |
| [`mme-local gui`](#mme-local-gui) | `python -m mme.extraction gui` | `make local-gui` | the same, in its window | 1 · Local extraction |
| [`mme-dois`](#mme-dois) | `python -m mme.web.Fetch_DOIs.get_dois` | `make doi` | 1 · Fetch DOIs: collects the DOIs of the topic | 2 · Web scraping › 1 · Fetch DOIs |
| [`mme-web`](#mme-web) | `python -m mme.web run` | `make web` | search, review, download and extract | 2 · Web scraping › 2 · Search, 3 · Download, 4 · Extract |
| [`mme-web gui`](#mme-web-gui) | `python -m mme.web gui` | `make web-gui` | the same, in its window | 2 · Web scraping |
| [`mme-web update`](#mme-web-update) | `python -m mme.web update` | `make update` | every job run before, searched for the papers published since | **only in a terminal** |
| [`mme-web pdfs`](#mme-web-pdfs) | `python -m mme.web pdfs` | `make source-pdfs` | the PDFs behind a ranking, in one folder | **only in a terminal** |
| [`mme-web coverage`](#mme-web-coverage) | `python -m mme.web coverage` | `make coverage` | how far each job's papers went, and by publisher | 2 · Web scraping › Coverage… |
| [`mme-classify`](#mme-classify) | `python -m mme.classification` | `make classify` | sorts the materials by crystal and structure family | 3 · Classification › Classify everything |
| [`mme-classify gui`](#mme-classify-gui) | `python -m mme.classification gui` | `make classify-gui` | the same, in its window | 3 · Classification |
| [`mme-rank`](#mme-rank) | `python -m mme.ranking` | `make rank` | ranks the materials by activation energy | 4 · Ranking › Rank |
| [`mme-rank gui`](#mme-rank-gui) | `python -m mme.ranking gui` | `make rank-gui` | the same, in its window | 4 · Ranking |
| [`mme-ml-export`](#mme-ml-export) | `python -m mme.datasets` | `make ml-export` | prepares a dataset for machine learning into Ready for ML/ | 5 · ML datasets › Generate the dataset for ML |
| [`mme-ml-export gui`](#mme-ml-export-gui) | `python -m mme.datasets gui` | `make ml-gui` | the same, step by step in its window | 5 · ML datasets |
| [`mme-eval sheet`](#mme-eval-sheet) | `python -m mme.evaluation sheet` | `make eval-sheet` | draws papers, writes the workbook to annotate | Evaluate… › Make the Excel file |
| [`mme-eval score`](#mme-eval-score) | `python -m mme.evaluation score` | `make eval-score` | precision, recall, F1 against the annotations | Evaluate… › Compute the scores |
| [`mme-eval agree`](#mme-eval-agree) | `python -m mme.evaluation agree` | `make eval-agree` | agreement of two annotators | Evaluate… › Compare |
| [`mme-eval benchmark`](#mme-eval-benchmark) | `python -m mme.evaluation benchmark` | `make eval-benchmark` | MME against a keyword baseline and other tools, same papers | **only in a terminal** |
| [`mme-eval gold`](#mme-eval-gold) | `python -m mme.evaluation gold` | `make eval-gold` | the annotated papers as a public gold-standard dataset | **only in a terminal** |
| [`mme-eval reference`](#mme-eval-reference) | `python -m mme.evaluation reference` | `make eval-reference` | recall against curated databases (OBELiX, Liverpool) | **only in a terminal** |

## mme

*Every command* — every command in one: mme help, mme commands, mme <part> …. Same as `python -m mme.app.commands`; with make: `make help`. In the windows: ☰ Manual › Commands.

```text
usage: mme [-h] [--version] {help,commands,gui,local,web,dois,rank,classify,eval,ml-export} ...

Every command of MoukhlijMatExtract in one. `mme <part> …` runs a part (gui, local, web, dois,
rank, classify, eval, ml-export): mme local, mme web run, mme rank --domain cathode …

positional arguments:
  {help,commands,gui,local,web,dois,rank,classify,eval,ml-export}
    help                Every command at a glance, with the typical runs
    commands            Every command with all of its options
    gui                 Runs mme.app (mme-gui); add --help for its options
    local               Runs mme.extraction (mme-local); add --help for its options
    web                 Runs mme.web (mme-web); add --help for its options
    dois                Runs mme.web.Fetch_DOIs.get_dois (mme-dois); add --help for its options
    rank                Runs mme.ranking (mme-rank); add --help for its options
    classify            Runs mme.classification (mme-classify); add --help for its options
    eval                Runs mme.evaluation (mme-eval); add --help for its options
    ml-export           Runs mme.datasets (mme-ml-export); add --help for its options

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit
```

## mme-gui

*The one window* — opens the main window: one button per part. Same as `python -m mme.app`; with make: `make gui`. In the windows: the main window itself.

```text
usage: mme-gui [-h] [--version] [--install-app]

Open the MoukhlijMatExtract window: one button per part.

options:
  -h, --help     show this help message and exit
  --version      show program's version number and exit
  --install-app  add MoukhlijMatExtract to the programs of this computer, with its own name and
                 icon, to open this window without a terminal:
                 ~/Applications/MoukhlijMatExtract.app (macOS), the Start menu and the Desktop
                 (Windows), the applications menu (Linux)
```

## mme-local

*1 · Local extraction* — reads your PDFs into a database. Same as `python -m mme.extraction extract`; with make: `make local`. In the windows: 1 · Local extraction › Start extraction.

```text
usage: mme-local extract [-h] [--input INPUT] [--output OUTPUT] [--workers WORKERS] [--verbose]
                         [--domain {electrolyte,cathode,anode}] [--offline] [--rebuild]

options:
  -h, --help            show this help message and exit
  --input, -i INPUT     Directory containing input PDFs, relative to
                        ~/MoukhlijMatExtract (default: LocalExtraction/papers)
  --output, -o OUTPUT   Directory to write the extracted database into, relative to
                        ~/MoukhlijMatExtract (default:
                        LocalExtraction/local_output)
  --workers, -w WORKERS
                        Number of PDFs to process in parallel (default: 4)
  --verbose, -v         Enable debug-level logging
  --domain {electrolyte,cathode,anode}
                        What the papers are about (default: electrolyte): values of a material of
                        another kind are flagged, and the ranking leaves them out. Keep one output
                        folder per domain
  --offline             Do not complete the papers' title, authors, journal, DOI, year and license
                        from OpenAlex
  --rebuild             Extract every PDF again instead of only the new ones. The present database
                        files are not deleted: they are moved to <output>/previous_<date>/
```

## mme-local gui

*1 · Local extraction* — the same, in its window. Same as `python -m mme.extraction gui`; with make: `make local-gui`. In the windows: 1 · Local extraction.

```text
usage: mme-local gui [-h] [--input INPUT] [--output OUTPUT] [--workers WORKERS] [--verbose]
                     [--domain {electrolyte,cathode,anode}] [--offline]

options:
  -h, --help            show this help message and exit
  --input, -i INPUT     Directory containing input PDFs, relative to
                        ~/MoukhlijMatExtract (default: LocalExtraction/papers)
  --output, -o OUTPUT   Directory to write the extracted database into, relative to
                        ~/MoukhlijMatExtract (default:
                        LocalExtraction/local_output)
  --workers, -w WORKERS
                        Number of PDFs to process in parallel (default: as set in the window the
                        last time; 4 the first time)
  --verbose, -v         Enable debug-level logging
  --domain {electrolyte,cathode,anode}
                        What the papers are about (default: electrolyte): values of a material of
                        another kind are flagged, and the ranking leaves them out. Keep one output
                        folder per domain
  --offline             Do not complete the papers' title, authors, journal, DOI, year and license
                        from OpenAlex
```

## mme-dois

*2 · Web scraping* — 1 · Fetch DOIs: collects the DOIs of the topic. Same as `python -m mme.web.Fetch_DOIs.get_dois`; with make: `make doi`. In the windows: 2 · Web scraping › 1 · Fetch DOIs.

```text
usage: mme-dois [-h] [--version] [--count N] [--job JOB] [--max MAX] [--out OUT] [--refresh]
                [--no-expand]
                [keywords ...]

Collect DOIs for keywords into a CSV file (and the bare DOIs into a text file next to it). Each
run adds to the list.

positional arguments:
  keywords       e.g. "solid electrolyte" "LLZO garnet" (default: the queries of the job file)

options:
  -h, --help     show this help message and exit
  --version      show program's version number and exit
  --count, -n N  how many NEW DOIs to add to the list (1 or more), then stop. Without it there is
                 no limit: the search goes on until you stop it (Ctrl-C); what was found is kept
  --job JOB      job file whose queries, years, sources and max_per_query are used (default:
                 configs/electrolyte/sse.yaml)
  --max MAX      results asked from each source per keyword (default: the job's max_per_query,
                 else 100)
  --out OUT      CSV file (default: the job's doi_list, else WebScraping/Fetch_DOIs/dois.csv)
  --refresh      ask the sources again the keywords they already answered (by default a keyword a
                 source answered in the last 30 days is skipped)
  --no-expand    use only the keywords given: do not go on with keywords made of topic and
                 property words when they run dry
```

## mme-web

*2 · Web scraping* — search, review, download and extract. Same as `python -m mme.web run`; with make: `make web`. In the windows: 2 · Web scraping › 2 · Search, 3 · Download, 4 · Extract.

```text
usage: mme-web run [-h] [--job JOB] [--output OUTPUT] [--workers WORKERS] [--verbose]
                   [--stage {discover,fetch,extract}] [--yes] [--limit LIMIT] [--dois [FILE]]
                   [--check] [--probe-doi PROBE_DOI] [--rescreen] [--retry KIND [KIND ...]]
                   [--refresh] [--snowball] [--update] [--rebuild]

options:
  -h, --help            show this help message and exit
  --job JOB             Job file (YAML): what to search for, which papers to keep, what to extract
                        (default: configs/electrolyte/sse.yaml)
  --output, -o OUTPUT   Directory to write the extracted database into (default: the job's own,
                        beside its PDF folder — WebScraping/web_output for WebScraping/papers,
                        WebScraping/web_output_NAME for WebScraping/papers_NAME — so that two jobs
                        never share a database)
  --workers, -w WORKERS
                        Number of PDFs to process in parallel (default: 4)
  --verbose, -v         Enable debug-level logging
  --stage {discover,fetch,extract}
                        First stage to run. discover (default): search and screen, then stop for
                        your review if the job asks for one. fetch: after the review, fetch what
                        you approved and extract it. extract: only extract what is already fetched
  --yes                 Approve every proposed paper without a review
  --limit LIMIT         Fetch at most this many papers in this run
  --dois [FILE]         Search with DOIs: take in the DOIs of a list (default: the list of mme-
                        dois, WebScraping/Fetch_DOIs/dois.csv), check them like the keyword
                        results (OpenAlex record, abstract, topic score), then fetch the legal
                        open-access copies of those on topic and extract them — no keyword search.
                        (A plain run takes the job's doi_list in too.)
  --check               Test the setup (network, API keys, folders) and exit
  --probe-doi PROBE_DOI
                        With --check: an Elsevier DOI to test the Elsevier API key with
  --rescreen            First decide again, with the job's screening settings of now, the papers
                        screened before and not downloaded yet (after a word was changed, or
                        screen.propose_closed set to true). A yes or no set by hand in the review
                        list is decided again too
  --retry KIND [KIND ...]
                        First put back in line the papers given up on: failed, closed (no free
                        copy found, or three tries failed) and/or rejected (decided again with the
                        settings of now; the second copy of a paper that could not be had is tried
                        in its place). A no set by hand stays
  --refresh             Search again the queries already searched (by default a query a source
                        answered in the last 30 days is skipped)
  --snowball            Also follow the citations of the papers kept, for this run
                        (search.snowball in the job file): OpenAlex gives the papers each one
                        cites and the papers citing it, screened like the others
  --update              Search only for the papers published since this job's last search (from
                        that year on: the sources take years), then screen, download and extract
                        as usual — to keep a database current. A job never searched is searched in
                        full
  --rebuild             Extract every fetched PDF again instead of only the new ones. The present
                        database files are not deleted: they are moved to
                        <output>/previous_<date>/
```

## mme-web gui

*2 · Web scraping* — the same, in its window. Same as `python -m mme.web gui`; with make: `make web-gui`. In the windows: 2 · Web scraping.

```text
usage: mme-web gui [-h] [--job JOB] [--output OUTPUT] [--workers WORKERS] [--verbose]

options:
  -h, --help            show this help message and exit
  --job JOB             Job file (YAML): what to search for, which papers to keep, what to extract
                        (default: configs/electrolyte/sse.yaml)
  --output, -o OUTPUT   Directory to write the extracted database into (default: the job's own,
                        beside its PDF folder — WebScraping/web_output for WebScraping/papers,
                        WebScraping/web_output_NAME for WebScraping/papers_NAME — so that two jobs
                        never share a database)
  --workers, -w WORKERS
                        Number of PDFs to process in parallel (default: as set in the window the
                        last time; 4 the first time)
  --verbose, -v         Enable debug-level logging
```

## mme-web update

*2 · Web scraping* — every job run before, searched for the papers published since. Same as `python -m mme.web update`; with make: `make update`. Only in a terminal: no window does it.

```text
usage: mme-web update [-h] [--yes] [--all] [--workers WORKERS] [--verbose]

options:
  -h, --help            show this help message and exit
  --yes                 Approve every paper proposed without a review, for jobs that ask for one
  --all                 Also every job never run: searched in full, the whole literature of every
                        family and domain in one command (best with --yes, so that nothing waits
                        for a review)
  --workers, -w WORKERS
                        PDFs read at once while extracting
  --verbose, -v         Enable debug-level logging
```

## mme-web pdfs

*2 · Web scraping* — the PDFs behind a ranking, in one folder. Same as `python -m mme.web pdfs`; with make: `make source-pdfs`. Only in a terminal: no window does it.

```text
usage: mme-web pdfs [-h] [--top N] [--job JOB] [--output OUTPUT] [--folder FOLDER] [--verbose]
                    LIST

positional arguments:
  LIST                 A CSV with a paper_id column: the values.csv of a ranking, or your own

options:
  -h, --help           show this help message and exit
  --top N              Only the papers of the N best materials (the rank column)
  --job JOB            Job file: its papers folder and its download sources (default:
                       configs/electrolyte/sse.yaml)
  --output, -o OUTPUT  The database the papers are in (default: the job's own)
  --folder FOLDER      Where to put the PDFs (default: source_pdfs/ in the database)
  --verbose, -v        Enable debug-level logging
```

## mme-web coverage

*2 · Web scraping* — how far each job's papers went, and by publisher. Same as `python -m mme.web coverage`; with make: `make coverage`. In the windows: 2 · Web scraping › Coverage….

```text
usage: mme-web coverage [-h] [--output OUTPUT] [--verbose]

options:
  -h, --help           show this help message and exit
  --output, -o OUTPUT  Folder of the tables and the report (default: WebScraping/coverage)
  --verbose, -v        Enable debug-level logging
```

## mme-classify

*3 · Classification* — sorts the materials by crystal and structure family. Same as `python -m mme.classification`; with make: `make classify`. In the windows: 3 · Classification › Classify everything.

```text
usage: mme-classify [-h] [--version] [--source DIR [DIR ...]] [--out DIR] [--force]
                    [--materials-project]

Classifies the materials of the MoukhlijMatExtract databases by crystal-structure type (NASICON,
LISICON, garnet, ...) and by structure family (oxide, sulfide, halide, ...), and writes one
database per class.

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit
  --source, -s DIR [DIR ...]
                        Database folder(s) to read, the most trusted first (default:
                        LocalExtraction/local_output and WebScraping/web_output, whichever exist)
  --out, -o DIR         Folder to write the classes into (default: Classification/)
  --force, -f           Classify again even when the databases have not changed since the last run
  --materials-project   Then look up each material's experimentally observed structure: in
                        Materials Project (its own entry, or its parent compound's for a doped
                        composition), else in COD through OPTIMADE. Its family goes to the columns
                        mp_family, mp_check … of all_materials.csv and to materials_project.csv; a
                        material its papers give no family is then classified again with it (the
                        family the papers give is kept). Needs MP_API_KEY (free).

The window: mme-classify gui. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-classify gui

*3 · Classification* — the same, in its window. Same as `python -m mme.classification gui`; with make: `make classify-gui`. In the windows: 3 · Classification.

```text
usage: mme-classify gui [-h] [--source DIR [DIR ...]] [--out DIR] [--no-write]

The window of the classification.

options:
  -h, --help            show this help message and exit
  --source, -s DIR [DIR ...]
                        Database folder(s) to classify (default: LocalExtraction/local_output and
                        WebScraping/web_output)
  --out, -o DIR         Folder the class folders are written into (default: as it was left in the
                        window the last time; Classification/ the first time)
  --no-write            Only show the classes; write no file

MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-rank

*4 · Ranking* — ranks the materials by activation energy. Same as `python -m mme.ranking`; with make: `make rank`. In the windows: 4 · Ranking › Rank.

```text
usage: mme-rank [-h] [--source DIR [DIR ...]] [--rank-by {activation-energy,ionic-conductivity}]
                [--out DIR] [--criteria FILE] [--domain {electrolyte,cathode,anode}]
                [--policy {consensus,optimistic,conservative}] [--by-phase] [--all-values]
                [--origin {experimental,simulation}] [--attribution {this-work,cited}] [--ion ION]
                [--component NAME]
                [--kind {arrhenius,migration_barrier,bvse,local_hop,vtf,unspecified}]
                [--family NAME] [--element SYMBOL [SYMBOL ...]] [--min-confidence 0-1]
                [--materials-project] [--verified-only] [--stated-temperature-only]
                [--stated-composition-only] [--include-flagged] [--bootstrap N] [--top N]
                [--format FORMAT [FORMAT ...]] [--no-files] [--open] [--quiet] [--no-color]
                [--force] [--version]

Ranks the materials of the MoukhlijMatExtract database by activation energy (the lowest first, the
default) or by ionic conductivity at room temperature (the highest first, --rank-by ionic-
conductivity) and sorts them into the classes of the criteria file (Superionic, Performant,
Acceptable, Rejected) — one ranking per mobile ion (Li+, Na+, …) and per transport component
(bulk, grain boundary, total), never mixed.

options:
  -h, --help            show this help message and exit
  --source, -s DIR [DIR ...]
                        Results folder(s) to read, the most trusted first (default:
                        LocalExtraction/local_output and WebScraping/web_output, whichever exist)
  --rank-by {activation-energy,ionic-conductivity}
                        What the materials are ranked by: activation-energy (the lowest first,
                        classes of criteria.toml) or ionic-conductivity (at room temperature, the
                        highest first, classes of criteria_conductivity.toml). Default:
                        activation-energy
  --out, -o DIR         Folder to write the ranking into (default: SelectingTopMaterial/results,
                        or SelectingTopMaterial/results_ionic_conductivity for a ranking by
                        conductivity)
  --criteria FILE       Criteria file to use instead of the one shipped (its `quantity` must be
                        what --rank-by asks for)
  --domain {electrolyte,cathode,anode}
                        What the materials are, for a ranking by activation energy: electrolyte
                        (criteria.toml), cathode (criteria_cathode.toml) or anode
                        (criteria_anode.toml), unless --criteria names a file (default:
                        electrolyte)
  --policy {consensus,optimistic,conservative}
                        Which value stands for a material that has several: consensus = median of
                        the material's values; optimistic = best value reported for the material
                        (lowest Ea, highest conductivity); conservative = worst value reported for
                        the material (highest Ea, lowest conductivity) (default: the one of the
                        criteria file)
  --by-phase            Rank the phases of a composition apart (cubic / tetragonal, β / γ) when
                        the database names them
  --force, -f           Rank again even when nothing has changed since the last ranking written
  --version             show program's version number and exit

which values take part:
  --all-values          Rank every value in range. By default the ranking is strict: only
                        materials that hold the mobile ion and have 3 values or more from 2 papers
                        or more, of one kind of energy (arrhenius, unless --kind names another)
                        or, for a conductivity, at a temperature the paper states
  --origin {experimental,simulation}
                        Only measured values, or only computed ones
  --attribution {this-work,cited}
                        Only the papers' own results, or only the values they cite
  --ion ION             Rank one mobile ion only: Li+, Na+, K+, Ag+, Cu+, Mg2+, Zn2+, Ca2+, Al3+,
                        Cs+, Rb+, H+, O2-, F- (Li or Na is enough). By default each ion is ranked
                        on its own, into a folder of its own
  --component NAME      Rank one transport component only: bulk, grain_boundary (or "grain
                        boundary"), total. By default each is ranked on its own, into a folder of
                        its own
  --kind {arrhenius,migration_barrier,bvse,local_hop,vtf,unspecified}
                        Rank one kind of energy only (the energy_kind column): arrhenius (the
                        slope of long-range transport: impedance, molecular dynamics),
                        migration_barrier (a static barrier of one hop, NEB), bvse, local_hop (NMR
                        relaxation), vtf. Different kinds are different quantities: arrhenius by
                        default, all of them with --all-values
  --family NAME         Only the materials of this crystal family, as 3 · Classification gives it
                        (garnet, NASICON, argyrodite, "no known crystal family", …). Run the
                        classification first: the extraction knows the family of some materials
                        only
  --element SYMBOL [SYMBOL ...]
                        Only the materials that contain these elements (--element Na: the sodium
                        conductors)
  --min-confidence 0-1  Only the values the extraction gave at least this confidence (default:
                        all)
  --materials-project   Also write materials_project.csv: each ranked material beside its
                        Materials Project entry (stability, band gap, space group, link). Needs
                        MP_API_KEY (free); the ranking itself is unchanged
  --verified-only       Rank only the values a person checked (the Verify tab of windows 1 and 2):
                        correct or corrected. Values marked wrong never take part, with or without
                        this option
  --stated-temperature-only
                        Ranking by ionic conductivity: only the conductivities whose temperature
                        the paper states (at room temperature). It is the default; with --all-
                        values, those quoted without a temperature take part too, taken to be at
                        room temperature and marked "room temperature assumed" (a value of a high-
                        temperature phase can be among them)
  --stated-composition-only
                        Only the materials of a definite composition: leaves out the doped samples
                        whose amount the paper does not state (Ga-doped Li7La3Zr2O12) and the
                        series without their x (Li1+xAlxTi2-x(PO4)3). By default they are ranked
                        as entries of their own, and marked
  --include-flagged     Also rank the values the extraction flagged (plausibility "check: …"):
                        outside 0.05–1.5 eV, or the transport of electrons or of another element
                        than a conducting ion. By default they are left out

what is shown and written:
  --bootstrap N         Resamplings of the values behind the rank intervals (rank_95, p_top10;
                        default 1000, 0: none)
  --top N               Keep the first N materials that pass, in the terminal and in top_materials
  --format FORMAT [FORMAT ...]
                        Files to write: csv, xlsx, json, html (default: all of them)
  --no-files            Show the ranking, write nothing
  --open                Open the report in the browser once written
  --quiet, -q           Say nothing but what goes wrong
  --no-color            No colours in the terminal

The database is only read. Each ranking is written into a folder of its own —
SelectingTopMaterial/results/Li/bulk/, Li/grain_boundary/, Li/total/, Na/bulk/, …
(results_ionic_conductivity/ for a ranking by conductivity) — with summary.csv beside them. The
window: mme-rank gui (mme-rank gui --help for its options). MoukhlijMatExtract (MME) — Created by
Younes Moukhlij.
```

## mme-rank gui

*4 · Ranking* — the same, in its window. Same as `python -m mme.ranking gui`; with make: `make rank-gui`. In the windows: 4 · Ranking.

```text
usage: mme-rank gui [-h] [--source DIR [DIR ...]]
                    [--rank-by {activation-energy,ionic-conductivity}] [--out DIR]
                    [--criteria FILE] [--all-values]

The window of the selection.

options:
  -h, --help            show this help message and exit
  --source, -s DIR [DIR ...]
                        Results folder(s) to offer, the most trusted first (default:
                        LocalExtraction/local_output, WebScraping/web_output)
  --rank-by {activation-energy,ionic-conductivity}
                        What the window ranks by first: activation-energy or ionic-conductivity
                        (default: as it was left in the window the last time; activation-energy
                        the first time)
  --out, -o DIR         Folder to write the ranking into (default: SelectingTopMaterial/results,
                        or results_ionic_conductivity for a ranking by conductivity)
  --criteria FILE       Criteria file to use instead of the one shipped
  --all-values          Open with “Strict” unticked: every value in range ranked
```

## mme-ml-export

*5 · ML datasets* — prepares a dataset for machine learning into Ready for ML/. Same as `python -m mme.datasets`; with make: `make ml-export`. In the windows: 5 · ML datasets › Generate the dataset for ML.

```text
usage: mme-ml-export [-h] [--version] [--list] [--settings SETTINGS] [--family FAMILY]
                     [--target TARGET]
                     [--component {bulk,grain_boundary,total,total_stated,total_assumed,surface,any}]
                     [--origin {experimental,simulation,any}]
                     [--attribution {this-work,cited,any}] [--kind KIND] [--ion ION]
                     [--temperature TEMPERATURE] [--min VALUE_MIN] [--max VALUE_MAX]
                     [--include-flagged] [--no-needs-check] [--min-confidence MIN_CONFIDENCE]
                     [--verified-only] [--keep-duplicates] [--per-value] [--min-values MIN_VALUES]
                     [--name NAME] [--out OUT]

Prepare datasets for machine learning: one family of materials, one property, one transport
component and origin, filtered for quality — one dataset per mobile ion (Li+, Na+, …), or one with
all of them (--ion all). Written to ~/MoukhlijMatExtract/Ready for ML/<name>_<ion>/ (dataset.csv,
values.csv, excluded.csv, README.md, settings.json).

options:
  -h, --help            show this help message and exit
  --version             show program's version number and exit
  --list                List the families, with how many values of each property
  --settings SETTINGS   Make again the dataset of a settings.json (other options override it)
  --family, -f FAMILY   garnet, NASICON, oxide … (a class of Classification), or a database such
                        as database:WebScraping/web_output
  --target, -t TARGET   Ea (activation energy), sigma (ionic conductivity), sigma_e (electronic
                        conductivity) or D (diffusion coefficient)
  --component, -c {bulk,grain_boundary,total,total_stated,total_assumed,surface,any}
                        Transport component (default: any). total_stated: the paper names it
                        total; total_assumed: no component named, taken as total (a pellet)
  --origin, -o {experimental,simulation,any}
                        Measured or computed (default: any)
  --attribution {this-work,cited,any}
                        The paper's own results, cited ones, or any (default: this-work)
  --kind KIND           Activation energies: kind of energy (default: arrhenius; any for all)
  --ion ION             Mobile ion: Li+, Na+ … (Li or Na is enough), each (the default: one
                        dataset per ion, its name ending in _Li, _Na …), or all (one dataset with
                        every ion, told apart by its mobile_ion column, its name ending in
                        _all_ions). Does not apply to sigma_e, which electrons carry: one dataset
  --temperature TEMPERATURE
                        Conductivities and diffusion: any, room, or a range in K such as 300-400
  --min VALUE_MIN       Smallest value kept (in the property's unit)
  --max VALUE_MAX       Largest value kept (in the property's unit)
  --include-flagged     Keep the values the extraction flagged
  --no-needs-check      Leave out the values marked worth a look too
  --min-confidence MIN_CONFIDENCE
                        Smallest extraction confidence kept (0 to 1)
  --verified-only       Only the values checked by hand
  --keep-duplicates     Keep a value repeated in its paper or quoted from another paper (default:
                        counted once, its original kept)
  --per-value           dataset.csv with one row per value, not per material
  --min-values MIN_VALUES
                        A material needs at least this many values (default 1)
  --name NAME           Name of the dataset folder (default: made from the settings)
  --out OUT             Folder to write into (default: ~/MoukhlijMatExtract/Ready for ML)

Examples: mme-ml-export --list · mme-ml-export --family garnet --target Ea --component bulk
--origin experimental · mme-ml-export --family NASICON --target sigma --temperature room · mme-ml-
export --family NASICON --target Ea --ion all · mme-ml-export gui
```

## mme-ml-export gui

*5 · ML datasets* — the same, step by step in its window. Same as `python -m mme.datasets gui`; with make: `make ml-gui`. In the windows: 5 · ML datasets.

```text
usage: mme-ml-export gui [-h] [--version]

The window of the ML datasets: choose the family, the property, the component, the origin and the
filters step by step, then generate the dataset into ~/MoukhlijMatExtract/Ready for ML/.

options:
  -h, --help  show this help message and exit
  --version   show program's version number and exit

MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-eval sheet

*Evaluation* — draws papers, writes the workbook to annotate. Same as `python -m mme.evaluation sheet`; with make: `make eval-sheet`. In the windows: Evaluate… › Make the Excel file.

```text
usage: mme-eval sheet [-h] [--source DIR [DIR ...]] [--papers N] [--seed SEED] [--out FILE]
                      [--force | --delete-old] [--all-papers] [--any-subject] [--no-download]

Draws papers at random from the databases — with and without extracted values, so recall is
measured honestly — and writes a workbook with every value extracted from them, to mark correct /
partly / wrong, and a sheet for the values missed. The same databases and seed give the same
papers. A paper listed in papers_already_read.txt, beside the workbook (a file name or a DOI a
line), is never drawn: put there those the extraction rules were written or checked with.

options:
  -h, --help            show this help message and exit
  --source, -s DIR [DIR ...]
                        Results folder(s) to draw from, the most trusted first (default:
                        LocalExtraction/local_output and WebScraping/web_output, whichever exist)
  --papers, -n N        How many papers to draw (default: 60; 50–100 is usual for a publication)
  --seed SEED           Seed of the random draw (default: 20261114)
  --out, -o FILE        Workbook to write (default: Evaluation/annotation.xlsx)
  --force               Replace an existing workbook; the old one is kept as <name>.<date>.xlsx
  --delete-old          Replace an existing workbook and delete the old one (and the checks in it)
  --all-papers          Draw from every paper. By default only the papers with a legal copy
                        recorded (or your own PDFs, part 1) are drawn, so the scores never rest on
                        a copy of unknown origin
  --any-subject         Draw from the papers of any subject. By default, in the database of a job,
                        only the scientific articles about batteries are drawn (by title, abstract
                        and kind of document, never by the values extracted)
  --no-download         Draw only from the papers whose PDF is still on this computer. By default
                        every paper can be drawn, and the PDFs deleted since the extraction are
                        downloaded again, from the legal sources of the job, into <workbook>_pdfs/

Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) →
mme-eval score. After changing the program and extracting again: mme-eval score --source
LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same
reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-eval score

*Evaluation* — precision, recall, F1 against the annotations. Same as `python -m mme.evaluation score`; with make: `make eval-score`. In the windows: Evaluate… › Compute the scores.

```text
usage: mme-eval score [-h] [--gold FILE] [--source DIR [DIR ...]] [--out DIR] [--seed SEED]
                      [--predictions CSV [CSV ...]]

Precision, recall, F1 and accuracy per property and overall, from the marks (TP: marked correct;
FP: partly or wrong; FN: partly or missed), with 95 % bootstrap intervals, and the errors. A newer
run (--source) or another tool (--predictions) is scored by pairing its values with the reference
values. Only the papers marked done are scored.

options:
  -h, --help            show this help message and exit
  --gold, -g FILE       The annotated workbook (default: Evaluation/annotation.xlsx)
  --source, -s DIR [DIR ...]
                        Score the values now in these results folders (a newer run) instead of
                        those the workbook was made from
  --out, -o DIR         Folder of the report (default: Evaluation/scores)
  --seed SEED           Seed of the bootstrap (default: 20261114)
  --predictions, -p CSV [CSV ...]
                        Other tools' values for the same papers (ChemDataExtractor, …), each a CSV
                        with paper_id, property, material, value [, unit, component, origin,
                        confidence]: scored the same way and compared with MoukhlijMatExtract
                        (comparison.md, paired bootstrap)

Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) →
mme-eval score. After changing the program and extracting again: mme-eval score --source
LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same
reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-eval agree

*Evaluation* — agreement of two annotators. Same as `python -m mme.evaluation agree`; with make: `make eval-agree`. In the windows: Evaluate… › Compare.

```text
usage: mme-eval agree [-h] first second

On the papers both marked done: Cohen's kappa of the verdicts, the raw agreement, and the F1 of
one reference set against the other.

positional arguments:
  first       The workbook of the first annotator
  second      The workbook of the second annotator

options:
  -h, --help  show this help message and exit

Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) →
mme-eval score. After changing the program and extracting again: mme-eval score --source
LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same
reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-eval benchmark

*Evaluation* — MME against a keyword baseline and other tools, same papers. Same as `python -m mme.evaluation benchmark`; with make: `make eval-benchmark`. Only in a terminal: no window does it.

```text
usage: mme-eval benchmark [-h] [--gold FILE] [--source DIR [DIR ...]] [--tool NAME=CSV]
                          [--no-baseline] [--out DIR] [--seed SEED]

Scores MoukhlijMatExtract, a keyword baseline (a number with the property's unit in a sentence
naming the property, read from the same PDFs) and every other tool given (ChemDataExtractor, an
LLM prompt …, each a CSV of its values for the same papers) against the annotated workbook:
precision, recall and F1 with 95 %% intervals, per property, the paired difference with each, and
a figure. Only the papers marked done are scored.

options:
  -h, --help            show this help message and exit
  --gold, -g FILE       The annotated workbook (default: Evaluation/annotation.xlsx)
  --source, -s DIR [DIR ...]
                        MoukhlijMatExtract's values now in these results folders (a newer run)
                        instead of those the workbook was made from
  --tool, -t NAME=CSV   Another tool's values for the same papers, e.g. ChemDataExtractor=cde.csv
                        (columns paper_id, property, material, value [, unit, component, origin,
                        confidence]); repeat for several
  --no-baseline         Leave the keyword baseline out
  --out, -o DIR         Folder of the benchmark (default: Evaluation/benchmark)
  --seed SEED           Seed of the bootstrap (default: 20261114)

Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) →
mme-eval score. After changing the program and extracting again: mme-eval score --source
LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same
reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-eval gold

*Evaluation* — the annotated papers as a public gold-standard dataset. Same as `python -m mme.evaluation gold`; with make: `make eval-gold`. Only in a terminal: no window does it.

```text
usage: mme-eval gold [-h] [--gold FILE] [--second FILE] [--name NAME] [--out DIR]

Writes the reference values of the annotated workbook, value by value (correct, partly correct and
missed), with the papers, the annotation guide, the agreement of two annotators when a second
workbook is given, a datasheet (README.md), .zenodo.json and SHA256SUMS. Sentences of papers whose
licence does not allow sharing are left out.

options:
  -h, --help       show this help message and exit
  --gold, -g FILE  The annotated workbook (default: Evaluation/annotation.xlsx)
  --second FILE    A second annotator's copy of the workbook: its agreement (Cohen's kappa) goes
                   in the set
  --name NAME      Name of the dataset folder (default: the workbook's name)
  --out, -o DIR    Folder the dataset is written in (default: Evaluation/gold_standard)

Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) →
mme-eval score. After changing the program and extracting again: mme-eval score --source
LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same
reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```

## mme-eval reference

*Evaluation* — recall against curated databases (OBELiX, Liverpool). Same as `python -m mme.evaluation reference`; with make: `make eval-reference`. Only in a terminal: no window does it.

```text
usage: mme-eval reference [-h] [--db {liverpool,obelix} [{liverpool,obelix} ...]] [--no-fetch]
                          [--against FOLDER] [--limit N] [--refresh] [--workers WORKERS]
                          [--predictions CSV [CSV ...]]

Downloads curated databases of solid electrolytes, fetches the legal open copies of their papers
into Evaluation/reference/papers/ (apart from your databases), extracts them into
Evaluation/reference/output/, and finds each curated entry among the extracted ionic
conductivities: same composition, same value (0.1 decade; 2 %), compatible temperature. Each step
is skipped when already done; PDFs you add by hand to the papers folder are read too.

options:
  -h, --help            show this help message and exit
  --db {liverpool,obelix} [{liverpool,obelix} ...]
                        Which databases (default: all)
  --no-fetch            Do not look for more papers; compare what is there
  --against FOLDER      Instead: compare a results folder of yours (e.g.
                        WebScraping/web_output_garnet) with the curated databases, material by
                        material, whatever the papers — how much of them it covers, and how far
                        its room-temperature conductivities are from theirs
  --limit N             Look for at most N more papers in this run
  --refresh             Download the curated databases again
  --workers, -w WORKERS
                        PDFs extracted in parallel (default: 4)
  --predictions CSV [CSV ...]
                        Other tools' values for the same PDFs (Evaluation/reference/papers/),
                        scored the same way, side by side in the report (columns paper_id,
                        property, material, value, unit)

Typical use: mme-eval sheet → annotate Evaluation/annotation.xlsx (its Guide sheet says how) →
mme-eval score. After changing the program and extracting again: mme-eval score --source
LocalExtraction/local_output WebScraping/web_output, to measure the new version against the same
reference. MoukhlijMatExtract (MME) — Created by Younes Moukhlij.
```
