# WebScraping — Part 2

A part of [MoukhlijMatExtract (MME)](../../../README.md) · Author: Younes Moukhlij

Instead of collecting PDFs by hand, describe what you are looking for and let the program find the
papers, fetch the ones you can legally read, and extract from them with the pipeline of
[mme.extraction](../../extraction/README.md).

| | |
|---|---|
| **Input** | the job file `configs/electrolyte/sse.yaml` (what to search for) and the web |
| **Output** | the PDFs in `WebScraping/papers/downloaded papers/`, and the database `WebScraping/web_output/` — the same files as [mme.extraction's](../../extraction/README.md#output) |
| **Read by** | [SelectingTopMaterial](../../ranking/README.md) and [Crystal and Structure Classification](../../classification/README.md) |

## Set up (once)

Install once, as the [main README](../../../README.md#install) says (Tesseract included),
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
python -m mme.web                    # search, screen, download and extract — all of it
python -m mme.web --check            # test the setup (network, keys, folders) first, if you like
python -m mme.web gui                # the same steps in a window
```

At each start (`mme-web`, `mme-dois`, the Web scraping window) the API keys that are set are checked — one small
request each, about two seconds: a key its service refuses (expired, revoked, mistyped, a subscription ended) is said, with
where a new one is had. In the Web scraping window, a red badge on **API keys…** counts the refused keys; a click opens
the keys, each with what its service answered, and **Check again**. The Classification window does the same for the key
of Materials Project. `MME_SKIP_KEY_CHECK=1` turns the automatic check off.

One command runs every stage: it searches, keeps the papers whose title and abstract score
(`screen.min_score`), downloads them and extracts them into `WebScraping/web_output/`. To look at
the list before anything is downloaded, set `review: true` in the job file: the command then stops
after the search, you set `decision` in `WebScraping/papers/candidates.csv` (or in the window's
table), and `python -m mme.web --stage fetch` goes on from there.

| Option | What it does |
|---|---|
| `--job FILE` | The job file: what to search for, which papers to keep, what to extract (default: `configs/electrolyte/sse.yaml`) |
| `--output DIR`, `-o` | Where the database goes (default: the job's own — `WebScraping/web_output` for the PDF folder `WebScraping/papers`, `WebScraping/web_output_NAME` for `WebScraping/papers_NAME`) |
| `--stage discover\|fetch\|extract` | The first stage to run (default: `discover`, i.e. all of them) |
| `--limit N` | Fetch at most N papers in this run |
| `--yes` | Approve every proposal without a review, even with `review: true` |
| `--check` | Test the setup (network, API keys, folders) and exit |
| `--rebuild` | Extract every fetched PDF again; the present database files are moved to `<output>/previous_<date>/` (a database written by an earlier version is rebuilt so without being asked), and every paper of it comes back |
| `--workers N`, `-w` | PDFs read in parallel (default: 4) |

A run is resumable at every step (everything is recorded in `WebScraping/papers/ledger.sqlite`):
run the same command again after a crash, a Ctrl-C or a review and it carries on, never fetching a
paper twice. The same steps are buttons in [the window](#the-window), with the review done in a
table instead of a spreadsheet.

Each job keeps its own ledger and its own database, but a download also asks the rest of
`~/MoukhlijMatExtract` about each paper, by its DOI (`elsewhere.py`): the ledgers of the other jobs
(`WebScraping/papers*/`, and the folder of each job file of `configs/`) and every database
(`WebScraping/web_output*/papers.csv`, `LocalExtraction/*/papers.csv`). A paper whose PDF is still in
another job's folder, with the record of its legal source, is **copied** from there (its sidecar keeps
that source and says where it was copied from), not downloaded again; one another job extracted but
whose PDF is gone there is downloaded for this job, and the log says so. The other jobs are only read.

What happens to a PDF you delete: before it was extracted, it is downloaded again (or copied from
another job); after it was extracted, it is not — its values are in the database. If the database
itself is deleted (or a paper is taken out of it), the paper counts as not extracted again: extracted
again while its PDF is there, downloaded again if it is gone. Delete the PDFs to free room, but keep
`ledger.sqlite`: deleting the papers folder with it (*Delete outputs…*) makes the job start afresh.

Your e-mail and keys (Elsevier, Wiley, CORE, Springer Nature, NASA ADS, ...), all optional and all
free, go in `~/MoukhlijMatExtract/.env` — or in **API keys…** in the window (one card per
organization), which writes that file. The file
already has an empty line for each one; a source whose key is empty is skipped, and `--check` says
where each key is had (see [Where papers are searched for](#where-papers-are-searched-for)).

## The window

- **`python -m mme.web gui`** is `python -m mme.web`, one button per stage. *Search* asks the
  sources and screens the hits. The **Candidates** table is the review: filter it, select rows and
  press ✓ Yes / ✗ No — or the keys y and n — (a double click shows the abstract and why the paper
  was proposed). It is the same list as `WebScraping/papers/candidates.csv` — a list reviewed in a
  spreadsheet shows up here, and what you decide here is what the terminal's fetch stage reads.
  *Download* fetches the papers marked yes, each line saying where the copy came from or why none
  was had; *Extract* reads the downloaded articles into its results folder (by default right
  after the download).
  - **API keys…** shows one card per organization — your contact e-mail, Elsevier, Wiley, OpenAlex,
    Semantic Scholar, CORE, Springer Nature, NASA ADS, IEEE Xplore, Web of Science, The Lens, Dimensions,
    BASE — each with what
    its key opens, whether it is set, and a **Get a free key ↗** button to its sign-up page. They are
    saved in `~/MoukhlijMatExtract/.env`, readable by you alone.
  - **Search settings…** shows the job as a form — searches, years, sources, screening words, where
    copies are looked for, the properties to keep — each number within its bounds, and saves it as a
    job file the terminal reads too, keeping its comments and `# headings`. What may not change (the
    folder of the PDFs, the job's name) is shown, not offered; **Reset to defaults** puts back the
    shipped job.
  - **Options “Must see” ▾** opens what is set once or seldom: which steps follow one another, how many papers to download at
    most, the articles filter, the results folder, and the tools (Webscraping settings…, Check setup, Get the rest with
    my browser…, Delete outputs…). Folded away, a line says which options are on. They are kept: the window opens on the
    options and the job file of the last time. A results folder chosen by hand is used for every job; empty its field to
    go back to each job's own. Each time the window opens, after *Before you start*, a small window says
    what the Options hold and opens them (**Open the Options**), or is closed. **Don't show this message again** turns
    it off; the **Message** box of the Options brings it back.
  - **Evaluate…**, next to **4 · Extract**, measures how accurate the extraction in the results folder is
    (`mme/evaluation/README.md`).
  - **Check setup** (in the Options) is `--check`, line by line as each service answers: what works, what to look at, which services wait for a key and where it is had.
  - **Pause** holds the running step (what is under way finishes first) and **Resume** goes on.
    When the internet goes, the step says *No internet connection — waiting for it to come back* and
    goes on by itself once it is back, instead of taking every paper of the outage for failed.

## How it works

```
python -m mme.web
    │
    ▼
WebScraping/sources       — OpenAlex, arXiv, Crossref, Semantic Scholar, Europe PMC, OpenAIRE, DOAJ, J-STAGE,
                            CORE, Springer Nature, Scopus, NASA ADS, IEEE, Web of Science, Zenodo, DataCite,
                            PLOS, NASA NTRS, Figshare, OSF Preprints, LA Referencia, theses.fr, The Lens,
                            BASE, Dimensions: candidates
    ▼
WebScraping/abstracts     — OpenAlex's record of what the others found; the abstracts the records lacked
    ▼
WebScraping/screening     — score from title/abstract, flag preprints/duplicates/retractions → candidates.csv
    ▼
 (you review)             — only with `review: true`: set the `decision` column to yes/no
    ▼
WebScraping/resolve+fetch — publishers' APIs → open links → arXiv → repositories (PubMed Central, OSTI, HAL, CORE, ...);
                          only a real PDF with the right title is kept
    ▼
WebScraping/papers/downloaded papers/*.pdf (+ .json provenance)
    ▼
LocalExtraction's pipeline — the same tables, every cell answered → WebScraping/web_output/
```

The extraction is that of [mme.extraction](../../extraction/README.md), so this folder needs
the `mme/extraction/` folder beside it.

## Two ways in: keywords and DOIs

The window has one button for each: **1 · Fetch DOIs**, then **2 · Search**. Both start from the
keywords saved in the job file (`search.queries`), and both end in the same review, download and
extraction.

- **1 · Fetch DOIs** (or `mme-dois`) asks every search source of the job (`search.sources`: OpenAlex,
  Crossref, Semantic Scholar, arXiv, Europe PMC, OSTI.GOV, HAL, CiNii Research, …; one whose key is not set is
  left out, with a line saying so) the keywords — the sources of a keyword at the same time; a source
  slower than the others catches up on its own while the search goes on, and one that refuses sits out ten
  minutes, the watcher asking again what it refused — then more keywords made of the topic and
  property words. Once the last keyword is asked, the slower sources end their searches of the keywords of the
  job; the added keywords they had not reached are left for the next run. The searches missed (a key refused, a
  slow or busy site, an error) are counted at the end and listed one by one, with the reason, in
  `<the DOI list>.missed.csv`; the next run asks them first — the keywords most sources missed, then the others — and a
  run stopped before it came to them keeps them in the list. The job file saved while it runs, or an API key, holds
  for the run: what is added is asked, what is taken away is not, what is put back is asked all it missed. It saves
  only the DOIs, in
  `search.doi_list` (`WebScraping/Fetch_DOIs/dois.csv`) — a wide net (tens of thousands of DOIs, many
  off topic). The window shows how many are saved, and when they were fetched.
- **2 · Search** fetches no DOI itself: it searches with what is saved — the keywords, asked of each of
  the job's search sources, and the saved DOIs. Its steps, shown under the buttons (▶ under way, ✓ done):
  ① keywords in the sources → ② check the new papers and the saved DOIs — each DOI new to the project
  gets its OpenAlex record (abstract, open copies) — → ③ score them all on the topic and propose those
  with a legal copy known. A DOI not looked up yet (the search stopped first) is not scored on its bare
  title: the next search looks it up first. With no DOI saved, it says so and offers to search with the
  keywords only.
- **After 1 · Fetch DOIs, search the articles** (a box of the **Options**, off at first): the fetch goes on by
  itself into 2 · Search. It is read when the fetch ends, so it can be ticked during it. A fetch stopped, or one
  that failed, goes no further: to chain the two, give a number of DOIs rather than ending the fetch with Stop.
- **After 2 · Search, download the papers proposed** (a box of the **Options**): the search goes on by
  itself into 3 · Download, and — with **After 3 · Download, extract the papers** — into 4 · Extract: one click from the
  search to the database. A search stopped, or one that failed, goes no further. That last box
  also extracts the PDFs downloaded before and not extracted yet, not only what the download brought.
- In the terminal, `mme-web` does both in one command when `search.collect_dois: true` (Fetch DOIs
  first); `mme-web --dois` checks the saved DOIs and downloads what is on topic, without a keyword search.

Work already done is not done again: a DOI in the list is not added twice, nor its details looked up again once
OpenAlex and Crossref have answered; a paper in the ledger is not looked up again; a paper downloaded or extracted is
neither downloaded again nor asked an abstract for. A keyword a source answered in full is skipped for 30 days, then
asked again, to find the papers published since (`--refresh`: now).

## The stages

1. **Discover** — every query in the job is asked of every search source (`search.sources`, see
   [Where papers are searched for](#where-papers-are-searched-for)): OpenAlex (journals, arXiv and
   ChemRxiv alike; it also says whether and where a legal open-access copy exists, and flags
   retractions), arXiv and all the others. A list of DOIs / links / arXiv ids you already know
   can be added (`search.ids_file`), and the DOI list of Fetch DOIs is taken in (`search.doi_list`, see
   [Two ways in: keywords and DOIs](#two-ways-in-keywords-and-dois)). Then what was found is completed: a paper another source found is
   looked up in OpenAlex (its open copies, a retraction), and a paper whose record came without an
   abstract has one asked for (`search.abstract_sources`) — see [Missing abstracts](#missing-abstracts).
   That lookup is the **articles filter** (`screen.articles_filter`, the “Articles filter” box of the window):
   unticked, nobody is asked, and a paper without an abstract is proposed without a score (still not when it
   is retracted, or closed without `screen.propose_closed`) — the extraction sorts those papers out.
2. **Screen** — each candidate gets a score from its title and abstract (a topic word and a
   property word must both appear; a word in the title counts 2, in the abstract 1; each exclude
   word costs 3), and flags: `preprint`, `review`, `RETRACTED`, `no-abstract` (no service had one),
   `no-open-copy-known`,
   `duplicate-of:<paper>` (a preprint and its journal version are one paper; the published, fetchable
   one wins). The result is `WebScraping/papers/candidates.csv` — open it in a spreadsheet, sorted best
   first, with a `why` column showing which words scored. The `access` column says how a copy is
   expected to be had: `open`, through a publisher's API (`elsevier`, `wiley`), or `closed` — no
   open copy is known to the search. A closed paper is not proposed, unless the job sets
   `screen.propose_closed`: then the fetch stage asks the repositories for the authors' manuscript.
3. **Review** — only when the job sets `review: true` (`configs/electrolyte/sse.yaml` does not:
   the proposals are approved and fetched straight away). Set `decision` to `yes` or `no` (empty =
   still waiting) and save. The file may be saved by Excel with `;` between columns or in
   Windows-1252: both are read.
4. **Fetch** — for each approved paper the sources are tried in the job's order (`fetch.sources`,
   see [Where a copy is looked for](#where-a-copy-is-looked-for)): the publisher's own API, the
   open links OpenAlex knows (a landing page is followed to the PDF it declares for search
   engines), Unpaywall, arXiv, then the repositories. A file is kept only if it is a real PDF (not the
   paywall page a server sometimes sends under a `.pdf` name), at least article-sized, and its
   first pages carry the paper's title (not a supplement or another article). A refusal (401/403)
   or a `robots.txt` "Disallow" just means "next source" — nothing tries to get around one. A site
   that refuses three downloads in a row (HTTP 403) refuses programs, not one paper: it is not asked
   again for the rest of the run, and the papers it held do not lose a try for it.
   Failures are retried on the next runs, three attempts in all; a paper with no legal copy is
   marked `closed` ("needs a manual PDF": drop it into `LocalExtraction/papers/` and Project 1 handles it).
   The papers it could not get are listed after each download, with why and what to do — see
   [Papers to download by hand](#papers-to-download-by-hand).
5. **Extract** — Project 1's pipeline over `WebScraping/papers/downloaded papers/`, with the metadata the source reported
   (a better title, journal and DOI than can be guessed from a PDF's first page) — what the source
   did not report (a license, an OpenAlex id) is completed from OpenAlex — and only the data you
   asked for (`extract.properties`, `extract.require_material`). Every cell of every table is
   answered, as in [mme.extraction](../../extraction/README.md#no-open-answer). The result goes to
   the job's own database, beside its PDF folder: `WebScraping/web_output/` for `WebScraping/papers/`,
   `WebScraping/web_output_NAME/` for `WebScraping/papers_NAME/` (`--output` to choose another folder). Two jobs never
   share a database, and the web database stays apart from that of your own PDFs.
   Each run **appends** the papers it fetched to the tables already there, never losing a row — see
   [Adding papers to a database](../../extraction/README.md#adding-papers-to-a-database).

## What lands where

| Path | What |
|---|---|
| `WebScraping/papers/downloaded papers/<doi>.pdf` | A fetched paper, named from its DOI (`arxiv_<id>.pdf` for an arXiv-only paper), so its `paper_id` is stable across runs |
| `WebScraping/papers/downloaded papers/<doi>.json` | Its provenance: DOI, title, source, URL, license, retrieval date, SHA-256, page count, how well the title matched |
| `WebScraping/papers/ledger.sqlite` | One row per paper ever found, with its status: new → screened → approved/rejected → downloaded/closed/failed → extracted |
| `WebScraping/papers/candidates.csv` | The review list |
| `WebScraping/papers/download_status.csv` | Where every paper to download stands now, one line each, the ones that need you first: damaged (the next download deletes its PDF and gets it again), not downloaded (why, what to do), waiting, PDF deleted (downloaded again by the next download), to download, downloaded, extracted, extracted with its PDF deleted (not downloaded again: its values are in the database). Rewritten after every download and extraction |
| `WebScraping/papers/download_log.csv` | The history: one line per paper tried, every run kept |
| `WebScraping/papers/to_download_by_hand.csv` | Every paper the downloads could not get: DOI, title, journal, open-access status, reason, what to do, link |
| `WebScraping/papers/by_hand/` | Where you save the PDFs of that list from your browser; the next download takes them in |
| `WebScraping/web_output/` | The database of the web papers. In its `papers.csv`, `origin` = `web`, with `source_service`, `source_url`, `license`, `retrieved_at`, `file_sha256`, `openalex_id` and `metadata_basis` |

PDFs found in `WebScraping/papers/` itself (put there by hand, or by a version before January 2027) are moved into
`downloaded papers/` when the job is opened, and by each download and extraction. None is written over.

`WebScraping/papers/` is git-ignored: the PDFs are someone else's copyright. The keys are kept outside the repository, in `~/MoukhlijMatExtract/.env`, readable by you alone.

## The job file

`configs/electrolyte/sse.yaml` is a ready-made example for solid-state electrolytes. The job files are in
`~/MoukhlijMatExtract/configs/` (`resources/configs/` in the source code). Every key is optional
except `search`; a key the loader does not know is an error (a misspelled `min_score` would
otherwise quietly keep its default).

| Key | Meaning |
|---|---|
| `contact_email` | Sent to OpenAlex, Crossref and Unpaywall as the contact for polite use of their free APIs (Unpaywall requires one). Or set `MME_EMAIL`. It is never sent anywhere else |
| `search.queries` / `ids_file` / `years` / `sources` | What to search for, papers you already know, `[first, last]` year, and where to search (default: all of [this table](#where-papers-are-searched-for)) |
| `search.abstract_sources` | Who is asked, in this order, for the abstract a record lacked (default: `openaire, crossref, europepmc, semanticscholar, springernature, scopus, core, ads, ieee, plos`; `[]`: nobody) |
| `screen.articles_filter` | `true` (default): missing abstracts are looked up and every paper is scored; `false`: nobody is asked, and papers without an abstract are proposed unscored |
| `search.max_per_query`, `include_preprints` | How many candidates each source returns for each query (default 200) and whether preprints count |
| `screen.topic_words`, `property_words`, `exclude_words`, `min_score` | The screening rule above |
| `screen.relevance_score` | The selection criterion, set in the window's “Webscraping settings…”. `true` (default): a paper is proposed only when its score reaches `min_score` with a topic word and a property word. `false`: the score is still worked out and shown but decides nothing — every paper found is proposed (retracted papers and, without `propose_closed`, papers with no known free copy still are not), and no missing abstract is looked up |
| `screen.approve_rejected` | “Download the papers the screening rejected”, in the window's “Webscraping settings…”. `false` (default): a paper the score leaves out is not downloaded. `true`: it is approved for download all the same, at the end of every search and when “3 · Download” starts — those rejected by earlier searches too. Retracted papers, duplicates, papers with no known free copy (without `propose_closed`) and a no set by hand stay out |
| `screen.review` | `false` (as in `sse.yaml`): fetch the proposals straight away — one command does everything. `true` (the default of a job file that does not say): stop after screening so you can review |
| `screen.propose_closed` | `false` (default): a paper no open copy is known for is not proposed. `true`: it is, and the fetch stage asks every source for a copy; the ones nobody has end as `closed` — your list of papers to get by hand |
| `fetch.folder`, `sources`, `workers`, `max_pdf_mb` | Where PDFs go (`WebScraping/papers`), the sources and the order they are tried in (default: all of the table below), parallel downloads (3), size cap (60 MB) |
| `fetch.xml` | `true` (default): at the end of “3 · Download”, the publisher's XML of the open-access papers in the folder is saved beside their PDF, from Europe PMC (free, no key). `false`: not asked. In the window: “Webscraping settings…” |
| `fetch.xml_database` | `true`: also for the papers of the database whose PDF was deleted. `false` (default) |
| `extract.properties` | The wished data: only these properties are exported (empty = every property); names as in `properties.csv`, e.g. `Activation_Energy` — which covers migration barriers and every other name of it (a job file that still lists `Migration_Barrier` keeps working) |
| `extract.require_material` | Drop a numeric value that cannot be tied to a material (otherwise it goes to `unassigned_values.csv`) |

## Where papers are searched for

Every source of `search.sources` is asked every query (up to `max_per_query` papers each); the same
paper found by several of them is one candidate (by its DOI), and `found_by` says who found it. A
source that needs a key is skipped — with a line saying so — until the key is in
`~/MoukhlijMatExtract/.env`, where an empty line is waiting for it. Every key here is free.

| `search.sources` | What it is | Needs |
|---|---|---|
| `openalex` | The main index: journals, arXiv and ChemRxiv alike, with where an open copy is and retractions | — |
| `arxiv` | The preprints (`search.arxiv_categories`). When arXiv answers "too many requests" (HTTP 429, a limit per network address), the run goes on through OpenAlex's copy of the arXiv catalogue — the same papers with their arXiv PDF, without the subject categories | — |
| `crossref` | The registry of every DOI: journal articles and preprints, with the abstracts the publishers deposited | — |
| `semanticscholar` | Semantic Scholar's own search over journals and preprints | — (`SEMANTIC_SCHOLAR_API_KEY` makes it steadier) |
| `europepmc` | PubMed, PubMed Central and the preprint servers (ChemRxiv, Research Square, ...) | — |
| `openaire` | The European research graph: repositories, theses, Zenodo — often the abstract a journal record lacks | — |
| `doaj` | The Directory of Open Access Journals: every article can be read by anyone | — |
| `jstage` | Japan's journals (J. Ceram. Soc. Jpn., *Electrochemistry*, ...) | — |
| `core` | The full texts of the world's repositories — its search reads the full text, not only the abstract | `CORE_API_KEY`: https://core.ac.uk/services/api |
| `springernature` | Springer, Nature and BioMed Central journals, with their abstracts | `SPRINGER_NATURE_API_KEY`: https://dev.springernature.com/ (Basic plan) |
| `scopus` | Elsevier's index of every publisher's journals | `ELSEVIER_API_KEY` (the one of [Elsevier](#elsevier--sciencedirect)) |
| `ads` | NASA ADS: the physics literature, each journal paper with its arXiv version | `ADS_API_TOKEN`: https://ui.adsabs.harvard.edu/ → Settings → API Token |
| `ieee` | IEEE Xplore: the IEEE's journals and conferences (200 requests a day) | `IEEE_API_KEY`: https://developer.ieee.org/ |
| `wos` | Web of Science Core Collection, through its Starter API (titles and DOIs) | `WOS_API_KEY`: https://developer.clarivate.com/apis/wos-starter (Free Trial: 50 requests a day) |
| `zenodo` | CERN's open repository: papers, preprints, theses and reports deposited by their authors — often the free copy of a journal article, under the journal's DOI | — |
| `datacite` | The DOI registry of repositories and research centres: the papers, theses and reports they keep (arXiv's DOIs are left to `arxiv`) | — |
| `plos` | Every PLOS article, open access under CC BY, with its PDF (PLOS allows ten searches a minute: about 25 minutes for 233 queries, once a month) | — |
| `ntrs` | NASA's Technical Reports Server: reports, conference papers and articles released for public use | — |
| `figshare` | The repository of many universities (theses, papers) and former home of TechRxiv; the supporting-information files it also lists are left out | — |
| `osf` | The preprint servers OSF hosts — ECSarXiv (the Electrochemical Society's), engrXiv, EarthArXiv, … — through SHARE | — |
| `lareferencia` | The open repositories of Latin America and Spain: articles and theses, many in Spanish or Portuguese | — |
| `thesesfr` | Every doctoral thesis defended in France, with its abstract, and its full text (in HAL) when public | — |
| `osti` | OSTI.GOV, the US Department of Energy's index: articles (many as the public accepted manuscript), national-laboratory reports, theses | — |
| `hal` | HAL, the French national open archive: articles, theses and reports, most with the authors' full text | — |
| `cinii` | CiNii Research (NII, Japan): Japanese journals and the papers of Japanese researchers | `CINII_APPID` (optional, free): https://support.nii.ac.jp/en/cinii/api/api_outline → API User Registration |
| `umd`, `vtech` | The open repositories of the University of Maryland and Virginia Tech (United States): the articles their researchers deposited and their theses, with the file | — |
| `cambridge` | The same for the University of Cambridge (United Kingdom) | — |
| `toronto`, `calgary` | The same for the universities of Toronto and Calgary (Canada) | — |
| `aalto` | The same for Aalto University (Finland) | — |
| `ntu`, `unsw` | The same for NTU (Singapore) and UNSW Sydney (Australia) | — |
| `giessen`, `ulm`, `stuttgart`, `hannover`, `tuberlin`, `huberlin` | The same for the universities of Giessen, Ulm, Stuttgart and Hannover, the TU and the Humboldt University in Berlin (Germany) | — |
| `fraunhofer` | The same for the institutes of the Fraunhofer Society (Germany) | — |
| `minnesota`, `washington`, `wisconsin`, `colorado`, `delaware` | The same for the universities of Minnesota, Washington, Wisconsin and Delaware and Colorado State (United States) | — |
| `mit` | MIT's theses, and its open articles whose DOI is given, through TIMDEX, the service of its libraries made for programs. The files are not downloaded: their pages ask whether one is human. Each thesis comes with its link | — |
| `edinburgh` | The same as `cambridge` for the University of Edinburgh (United Kingdom) | — |
| `waterloo`, `alberta`, `mcmaster`, `ottawa`, `queens` | The same for the universities of Waterloo, Alberta, McMaster, Ottawa and Queen's (Canada) | — |
| `iiserpune`, `kyoto`, `brno` | The same for IISER Pune (India), Kyoto (Japan) and Brno University of Technology (Czechia) | — |
| `cnr` | The publications of the National Research Council of Italy, with their DOIs. Its files are on a site that refuses programs | — |
| `urfu` | The archive of the Ural Federal University (Yekaterinburg, Russia), a school of solid-state ionics: articles and theses, in Russian and English, with the file | — |
| `nims` | The Materials Data Repository of NIMS, Japan's National Institute for Materials Science: its researchers' articles, with the file (published version or accepted manuscript). Its terms open it to research and education | — |
| `kci` | The Korea Citation Index, the national index of Korea's scholarly journals. It gives the DOI and the abstract, no file | — |
| `koreascience` | KoreaScience, the articles and conference papers of Korea's scientific societies; many of their DOIs are registered in Korea and missing from the large indexes. Its robots.txt keeps programs from the PDFs: each paper comes with its link | — |
| `jim`, `materreports` | Two open Chinese journals, from their own sites: the Journal of Inorganic Materials (Shanghai Institute of Ceramics, Chinese Academy of Sciences) and Materials Reports, with the English abstract, the DOI and the PDF. The articles are in Chinese or English; many of their DOIs, registered in China, are missing from the large indexes | — |
| `polyu` | The archive of the Hong Kong Polytechnic University: articles with the journal's DOI and the file, most as the accepted manuscript | — |
| `ntutaiwan`, `nycu` | The same as `cambridge` for National Taiwan University (the records and theses, without files) and National Yang Ming Chiao Tung University (with the file) | — |
| `iitg`, `thapar` | The same for the theses of IIT Guwahati (slow, so asked once per material) and of the Thapar Institute (India). Thapar's robots.txt keeps programs from its files: each thesis comes with its link | — |
| `dnb` | The German National Library: the theses and many of the open-access articles published online in Germany, with its own copy of the file. It holds those of universities whose own sites forbid programs (Aachen, Karlsruhe, Darmstadt, …) | — |
| `swepub` | SwePub, the National Library of Sweden's index of the research of every Swedish university: articles and theses, with their abstracts and DOIs | — |
| `nva` | NVA, the Norwegian national research archive: articles and theses, with the files made public | — |
| `mpgpure` | MPG.PuRe, the archive of the Max Planck Society (Germany), the Institute for Solid State Research included, many with the file | — |
| `trdizin` | TR Dizin, the national index of the peer-reviewed journals of Türkiye | — |
| `istex` | ISTEX, the national archive of scientific journals France bought for its researchers: some thirty million articles (Elsevier, Springer, Wiley, ACS, RSC, …), few after 2021. Its search reads the full text. Its files are for the members of French universities and research bodies, who log in: they are not downloaded from it | — |
| `lens` | The Lens: 250 million works merged from Crossref, PubMed, OpenAlex and others | `LENS_API_TOKEN`: through your institution's subscription, or a non-commercial trial — https://www.lens.org/lens/user/subscriptions → API & Data |
| `base` | BASE (Bielefeld): 400 million documents from 11,000 repositories | `BASE_ACCESS=yes`, once BASE has registered your network's IP address (free for non-commercial research): https://www.base-search.net/about/en/contact.php |
| `dimensions` | Dimensions: 140 million publications with their abstracts | `DIMENSIONS_API_KEY`: free for non-commercial scientometric research, on application — https://www.dimensions.ai/scientometric-research/ |

### Full-text searches (OpenAlex)

`search.fulltext_queries` asks OpenAlex for every work whose **full text** holds each quoted phrase of a line —
`"activation energy" "ionic conductivity"` finds about 22,000 works, `"activation energy" "garnet" "ionic
conductivity"` about 2,200. These are the papers that report the data, whether or not their abstract says so.
Each phrase is searched exactly; up to `search.fulltext_max` works (100,000) are taken from each line, 200 to a
request; `search.fulltext_open_only: true` keeps those with a known free copy. A paper found this way counts as
having the property words (worth as much as in a title); its title or abstract must still have a topic word. A
paper turned down before only for lacking the property words is scored again. Without `OPENALEX_API_KEY` (free)
OpenAlex gives the first page only. A full-text search answered in full is not asked again for 30 days (or with
`--refresh`).

### Missing abstracts

Screening reads the title and the abstract, and many records come without the abstract: OpenAlex
does not carry Elsevier's (in the October 2026 run, 219 Elsevier papers were declined on their
title alone), and Scopus, J-STAGE and Web of Science give none. So before screening, each paper
without an abstract is asked about, in the order of `search.abstract_sources`, until one service
has it: OpenAIRE (it held half the missing Elsevier abstracts in a sample), Crossref, Europe PMC,
Semantic Scholar, Springer Nature (its own papers), Scopus (on your university's network, or with
`ELSEVIER_INSTTOKEN`), CORE, NASA ADS, IEEE and PLOS (their own papers). Each service is asked about a paper
once — one added to the job, or given its key, later is asked on the next run — and a paper that
was declined for want of an abstract is screened again once one is found. The `abstract_from`
column of `candidates.csv` says where each abstract came from, or who was asked.

What is not used, and why: ChemRxiv's and SciELO's own interfaces (behind a bot check that turns
programs away; OpenAlex, Crossref, Europe PMC and DOAJ list their papers anyway), Internet Archive Scholar (no interface for programs; its catalogue fatcat did not
answer), Research Square, Preprints.org, TechRxiv and SSRN (their preprints are registered with
Crossref, so `crossref` and `openalex` find them), CNKI, Wanfang and the other paid national
databases, Google Scholar, ResearchGate and Academia.edu (no interface for programs, and their
terms forbid scraping), and the shadow libraries (Sci-Hub, LibGen, Anna's Archive, Z-Library),
which distribute copyrighted papers unlawfully.

Tried in December 2026 and left out, because they do not let programs in or cannot be searched by keyword:
- **China:** ChinaXiv (no access for programs) and ChinaRxiv, its English mirror (searched:
  nothing on solid electrolytes), PubScholar and COAJ (no program interface), ScienceDB (data files), CNKI and the repositories of the
  Chinese Academy of Sciences' institutes, of Peking, Tsinghua, Shanghai Jiao Tong, SUSTech and ShanghaiTech and of the
  National Natural Science Foundation (their robots.txt), USTC (refused), Energy Storage Science and Technology and Acta
  Chimica Sinica (robots.txt), the journals of the Institute of Metal Research (a minute a search; Crossref has them).
- **Hong Kong and Taiwan:** HKU, CityU and CUHK (refused, or a bot check), HKUST, HKBU, Macau, Tsing Hua and Sun Yat-sen
  (their robots.txt).
- **India:** Shodhganga (its robots.txt), the Indian Institute of Science (refused, or under maintenance), NOPR (no
  search programs may use), the IITs of Bombay, Delhi, Madras, Kanpur, Kharagpur, Hyderabad, Gandhinagar and Mandi, the NITs
  of Karnataka, Trichy and Warangal, NCL, JNCASR, IACS, IGCAR, BARC and the laboratories on CSIR Central, CECRI included
  (their robots.txt), the Indian Academy of Sciences (refused), ScienceCentral (its search is closed), IndiaRxiv (nothing on
  electrolytes), the Raman Research Institute (almost nothing), NIIST and IIT Ropar (did not answer).
- **Japan:** the National Diet Library, Osaka, Hokkaido, Kobe and the repositories on JAIRO Cloud — Tokyo, Tohoku, Nagoya,
  Tsukuba, Hiroshima, RIKEN, AIST and most others — (their robots.txt; CiNii Research indexes them), IRDB, Kyushu and the
  Japan Atomic Energy Agency (refused, or a bot check), Tokyo Tech's T2R2 (its search closed in 2026).
- **Korea:** RISS, ScienceON, AccessON, DBpia, NTIS, OAK, KIST, KISTI, KRICT, KIER, KERI, KAERI, Hanyang, Inha and Pukyong (their
  robots.txt), Seoul National University, KAIST, POSTECH, UNIST, Ajou, SKKU, Yonsei and Kyung Hee (a web page or a bot
  check instead of an answer), Ewha (did not answer). KCI's own interface wants a key; its archive (`kci`) does not.
- **United States:** Harvard (its archive and its libraries' interface both refuse), Cornell, Michigan, Illinois and Texas (a bot check, or refused), Georgia Tech, Caltech and
  NDLTD (their robots.txt), NSF PAR (no program interface). DOE PAGES is part of `osti`.
- **United Kingdom and Europe:** Oxford, Imperial College and Cranfield (a bot check), UK Research and Innovation's
  Gateway to Research (its interface was retired), ETH Zurich, EPFL, Milan, Trinity College Dublin and Finna
  (refused, or a bot check), DiVA (it refuses the program; `swepub` lists what it holds).
- **France** (beside `hal`, `thesesfr` and `istex`): DUMAS, HAL's master's theses (searched: nothing on electrolytes),
  Persée, Sudoc, scanR, Episciences and Agritrop (their robots.txt), Gallica, Arts et Métiers and Lorraine (a bot check, or
  refused), the archives of Bordeaux and Toulouse, EDP Sciences and Isidore
  (did not answer), Pascal-Francis (closed for maintenance). HAL and the large indexes hold many of their papers.
- **Germany** (beside `dnb`, `mpgpure`, `base`, `fraunhofer` and the six universities): Aachen, Jülich, Karlsruhe (KIT), both
  Munich universities, Regensburg, Duisburg-Essen, DESY, DLR and PTB (their robots.txt), Göttingen, Saarland, Halle and
  Magdeburg, Darmstadt, Bielefeld and the TIB (a bot check, or refused), the Free University of Berlin, Tübingen,
  Heidelberg, Bayreuth, Braunschweig, Paderborn, GSI and the Helmholtz-Zentrum Berlin (did not answer), Frankfurt, Münster,
  Dresden and BAM (no keyword search), Konstanz, Dortmund, Mainz and Kassel (searched: next to nothing on
  electrolytes). `dnb` holds many of their papers.
- **Canada:** British Columbia (its interface answers, its files are refused), Saskatchewan, York and Victoria (refused),
  Library and Archives Canada (a bot check).
- **Italy:** Padua, both Polytechnics (Milan, Turin), ENEA and the national thesis deposit (refused).
- **Russia:** Math-Net.Ru, NORA, Kazan and Tomsk State (robots.txt), South Ural (refused).
- **Spain and Latin America:** their universities are in `lareferencia` already.
- **Elsewhere:** NUS and KAUST (their robots.txt), the Australian National University (its files are refused), Trove (a key), CyberLeninka and Érudit (robots.txt, a bot check).

Many of their papers are found all the same, through the large indexes.

## The watcher

A site that limits requests ("too many requests", HTTP 429), is busy (HTTP 5xx) or does not answer
refuses a check that would work a little later: the search of one keyword in one source, or the
lookups and the download of one DOI. Such a check is not taken for an answer — not "nothing found",
not "no legal copy". The watcher ([`watcher.py`](watcher.py)) puts it on its **watch list** (a table
of `ledger.sqlite`, so it survives the end of the run), checks it again after **2, 5, 10 then 15
minutes** — the status line counts down; Pause holds the wait and Stop ends it — and leaves what is
still refused for the next run, which checks it first. A refused try does not count against a
paper's three tries. Nothing on the list is given up, however often it was refused.

**What was missed goes first.** Each new run begins with what the earlier ones missed ([`retry.py`](retry.py)). Only that
is asked again: a search answered in full waits its 30 days, so `--refresh` is not needed to get the missed ones.
- **2 · Search:** the searches on the watch list, those of every source, before any other. They are the ones refused, those
  not asked because their source kept refusing, those of a key refused, and those whose answer could not be read.
- **A source that refuses** three searches in a row rests 10 minutes, then 20, 40 and 60, while the others are asked. One
  search then says whether it is back. When the site says that its limit is used up until a given time (OpenAlex's
  free daily budget), it is left alone until then, and the end of the search does not wait for it.
- **3 · Download:** the papers a busy site refused, then those missed longest ago, then the papers never tried. A paper
  missed twice in a row or more comes first again after 1, 2, 4, 8, 16, then 30 days; before that it is tried after the new
  ones. One closed because three tries failed is tried again after the same days. One no source has a legal copy of is asked
  again after 30 days, after the new ones: a copy may have been deposited since.
- **“Download at most”:** the missed papers take half of the places, or more when fewer new ones wait.
- **“Retry the failed downloads”** (Options of the window), unticked: the missed papers are left alone and only new papers
  are downloaded. Ticked again, they come back, in the download under way too.
- **1 · Fetch DOIs:** the keywords of its list of missed searches.

**How a word is found.** A word is found in the title or the abstract whatever its case, with a space or a hyphen
between its parts, and in the plural. A formula (a word with a digit and a capital letter, such as `Li7La3Zr2O12`)
keeps its case, and is found however the text writes it: with spaces (`Li 7 La 3 Zr 2 O 12`), subscript digits or
`<sub>` tags. It is also found inside a longer formula: `La3Zr2O12` finds `Li6.4Ga0.2La3Zr2O12`, so the part of a
family's formula brings in its doped members.

**Settings changed after a search.** The ledger remembers the settings its papers were decided with. When they change —
the words, the minimum score, the relevance score, the articles filter, “Also keep papers no free copy is known for”
(`screen.propose_closed`), or an Elsevier or Wiley key — the papers not downloaded yet are decided again: at the end of
the next search, when the next “3 · Download” starts, or at once in a download under way. So a filter turned off lets in
all it had left out, and they are downloaded; one turned on leaves out those it does not want, also those in line. A yes
or no set by hand stays; papers downloaded, failed or closed, and duplicates, are left as they are. To do it now, press
“Re-screen with the settings…” in the Candidates tab, or run `mme-web run --rescreen`: a yes or no set by hand is then
decided again too.

**Papers given up on, tested again.** Missed papers are tried again by themselves (above). To have them all at once, “Test
again…” in the Candidates tab puts back in line the papers that failed, were
closed (no free copy found, or three tries failed) or were rejected, as you tick; `mme-web run --retry failed closed
rejected` does the same. The next “3 · Download” takes them, their tries counted afresh. A rejected paper is decided
again with the settings of now. A second copy (a preprint of an article of the list, say) is tried in the place of the
paper when that one failed or was closed: after it, and never both. Copies of papers that are there, and retracted
papers, stay out; so does a paper you answered No to, unless you tick it.

**A download source turned on after papers were given up on.** The ledger also remembers the download sources that could
be asked. One ticked, one whose key was set (Wiley's token, say), Elsevier's institutional token, or a larger “largest
PDF” since: the papers given up on without it are tried again by the next “3 · Download”, or at the end of the one under
way. A publisher's key brings back that publisher's papers only; a source that was off for a time, those given up on
meanwhile.

**The publisher's XML.** For open-access papers, Europe PMC gives the text as the publisher wrote it. It is saved beside
the PDF (`10.1021_x.xml` next to `10.1021_x.pdf`), and the next extraction reads the text from it: powers of ten,
citations and tables are stated there, not guessed. The PDF still gives the page of each value; without the PDF, the
page is `NONE`. A paper read from its PDF before is read again, once, and its rows are replaced — not when some of its
values were checked by hand. `papers.csv` says so in `extracted_with` (“text from the publisher's XML …”), and
`xml_status.csv`, in the papers folder, what was answered for each DOI; a paper without XML is asked again after 60 days.
Elsevier's own XML is another format and is not read.

**Downloading the papers the screening rejected.** Tick “Download the papers the screening rejected” in
“Webscraping settings…” (`screen.approve_rejected: true`). At the end of every search, and when “3 · Download”
starts, every paper the screening left out and not downloaded yet is approved for download, including those an
earlier search rejected, and the download takes them. Their `why` ends with “rejected by the screening, kept for
download”. A no you set by hand (in the table or typed in the review list), a duplicate, a retracted paper and, without
`propose_closed`, a paper with no known free copy stay out. Untick it, and those not downloaded yet are left out again.
Both hold for a download under way: the papers join it, or leave it.

The window says where they are:
- **“2 · Search does”** ends with “+ download the rejected too (Webscraping settings)”.
- **The pipeline line** says how many of the papers proposed were rejected by the screening and kept.
- **“3 · Download”** says it in its first line, “Downloading 73,571 paper(s) (69,973 of them rejected by the screening,
  kept for download by the Webscraping settings)”, and in the progress of each such paper.
- **The Candidates tab** marks their state “approved — rejected by the screening, kept for download”, and its filter
  “Rejected, kept for download” lists them alone.

**The papers a busy service refused, at the end of a download.** A site that answers "too many requests" (HTTP 429)
is asked less often for the rest of the run: at least 6 s between two requests, doubled at each new 429, up to
30 s (Semantic Scholar, for example: "one request every 30 s to it for the rest of this run"). The papers it
refused are tried again at the end of the download, after each pause of the watcher, **one after another**, as
many seconds apart as the slowest service asked for (5 s at least). A line of the Web scraping window, under the
status line, says how many papers wait, which services refused them, the pace they asked for and the round. It
stays on the step's card, until the next step. What is still refused after the last round stays on the watch list
and is tried first by the next “3 · Download”. A paper that waits only on services that did not answer at all
(down, not busy) is left for the next download at once.

At the end of each step it reports what was checked — in the log, and on the step's card. It looks
like this (the numbers are an example):

```
Watcher report — this run:
  keywords checked: 233 (231 answered by at least one source; 2 with a source still waiting)
  searches (keyword × source): 5,592 asked, 5,571 answered, 21 refused, 19 answered on a later try; 233 already done in the last 30 days
  DOIs checked: 620 — 431 downloaded (12 on a later try), 150 with no legal copy, 37 failed, 2 still refused (waiting)
In total (every run): 233 keywords answered in full by at least one source; 4,433 DOIs checked (…); waiting on the watch list: 2 searches (2 keywords) and 2 DOIs.
Asked first by the next search: openalex 2.
```

Fetch DOIs (`mme-dois`) has the same rounds for the keyword searches a source refused, and ends with
its own report: keywords checked, searches asked / answered / answered on a later try / still
refused, DOIs given by the sources, new, and in the list.

## Where a copy is looked for

Every source is a place that may lawfully give the paper to a program: the publisher's own
interface for it, an open-access link, or a repository the authors or their funder deposited the
paper in. They are tried in this order; a later one is only asked when the ones before it gave
nothing that could be kept.

| `fetch.sources` | What it is | Needs |
|---|---|---|
| `elsevier` | Elsevier's API: its open-access articles, and those your institution subscribes to | `ELSEVIER_API_KEY` (free) |
| `wiley` | Wiley's text-and-data-mining API: its open-access articles, and subscribed ones from your university's network | `WILEY_TDM_TOKEN` (free) |
| `springeroa` | Springer Nature's Open Access API: open-access Springer, Nature and BioMed Central articles | `SPRINGER_NATURE_OA_KEY` (free) |
| `aps` | The American Physical Society's API for its open-access articles (Physical Review ...) | — |
| `openalex` | The links the search records carry: the open-access files OpenAlex and the other search sources found (Zenodo, NTRS, OSF, Figshare, PLOS, …), then the repository pages that hold a copy (LA Referencia, theses.fr, BASE, DataCite — shown as `repository` in `source_service`), then the paper's own page when it is open | — |
| `unpaywall` | The open-access links Unpaywall knows, often more repository copies | a contact email |
| `publisher` | The article's own page at an open-access journal (MDPI, Frontiers, PLOS, Copernicus, BMC, Nature Communications, RSC Advances, …) or one an index says is open there: the PDF the page declares. Where the DOI points is asked of the DOI system first, so that the publisher's own robots.txt is the one consulted | — |
| `arxiv` | The paper's arXiv version: first from arXiv's public bulk copy on Google Cloud (the one the arXiv dataset on Kaggle points to, kept current), with no pause between files; else from arxiv.org (15 s between PDFs, as its robots.txt asks). Every arXiv link another source gives is taken from the bulk copy first too | — |
| `pmc` | PubMed Central's open-access set, read from the copy NCBI keeps in the cloud for programs | — |
| `osti` | OSTI.GOV: the accepted manuscript of work funded by the US Department of Energy | — |
| `hal` | HAL, the French open archive: the file deposited by the authors | — |
| `zenodo` | The file the authors deposited in Zenodo under the article's DOI | — |
| `datacite` | The copies university and research-centre repositories registered with DataCite as another form of the article (its accepted manuscript, its preprint) | — |
| `semanticscholar` | The arXiv version Semantic Scholar matched to a journal paper, and the repository copy it knows | — (`SEMANTIC_SCHOLAR_API_KEY` makes it steadier) |
| `ads` | The arXiv version NASA ADS matched to a journal paper, and the scan of an older article ADS keeps | `ADS_API_TOKEN` (free) |
| `openaire` | The copies in the university and national repositories OpenAIRE harvests | — |
| `core` | The copies CORE harvested from the world's repositories | `CORE_API_KEY` (free) |
| `crossref` | The links publishers register with Crossref for text mining (Springer, IOP and the Electrochemical Society, ...), followed like any page: robots.txt and a refusal are respected | — |
| `openalexpdf` | OpenAlex's own copy of an open-access paper: it keeps the PDF of some 70 million, also those whose publisher's site refuses programs. A free key gives about 100 files a day, less what the searches of that day used; only that free budget is spent, never credit bought on top of it. A paper it holds once the day's files are used up is filed as “OpenAlex has it (daily limit)”, and the next downloads ask again. Its record of the paper also names the open copies known today. Once in 30 days, the papers given up on (“no open copy found”) that it holds are tried again | `OPENALEX_API_KEY` (free) |
| `preprint` | The preprint of the article, on the server its authors posted it to (Research Square, OSF, Authorea, TechRxiv, EGUsphere, …), which Crossref links to the article; newest version first, its page's PDF under the server's robots.txt. Not ChemRxiv (it answers programs with a bot check), SSRN (its terms forbid automated downloads) or Preprints.org (it refuses programs) | — |
| `wayback` | The Internet Archive's copy of the open-access PDF of a paper under a Creative Commons licence, whose own link no longer gives it (moved, the site gone or down): the file as archived, unpacked when it is kept compressed | — |

The last thirteen look a paper up by its DOI, which is how a paper the search calls closed can still
arrive: its authors' manuscript sits in a repository (`screen.propose_closed`). What a repository
holds is usually that accepted manuscript — the same text and numbers as the journal's version,
not its layout. A preprint (`preprint`, `arxiv`) is the version before peer review: its numbers may
differ from the published ones, so it is asked after every source of the published article.

A job file written before `openalexpdf`, `preprint` and `wayback` existed gets them when it used every source of its
time; one that left sources out gets none. The job file now records the sources it knew
(`fetch.sources_known`): a new source you untick stays off. `source_service` in `papers.csv` says where each file came from.

**Tried and left out as download sources** (December 2026, on papers the garnet/NASICON job could not download): the
Internet Archive's index of papers, fatcat (no answer, and its robots.txt closes it), the Open Access Button (gone), the
US National Science Foundation's archive (none of 15 papers), and Figshare (for the journals of the ACS it holds the
supporting information, which carries the article's title but is not the article).

`python -m mme.web --check` shows which of these can be reached from where
you are and whether your keys work.

What to expect, from a sample of the solid-electrolyte job (October 2026): of 40 open-access
papers, OpenAlex's links and arXiv alone delivered 16, and the repositories brought that to 23
(PubMed Central 4, OpenAIRE 2, HAL 1). Of the 17 that still failed, 10 were open-access papers of
Wiley and Elsevier, whose web pages refuse scripts — that is what their two free keys are for —
and the others sat behind a bot check (MDPI, RSC, ChemRxiv, one repository). Of 40 papers the
search called closed, 1 had a deposited manuscript (OSTI): `screen.propose_closed` is worth
switching on for the list of papers to get by hand more than for the downloads.

## Elsevier / ScienceDirect

Elsevier papers are fetched through Elsevier's own API — the sanctioned way to read, by machine,
what a subscription includes — not by scraping ScienceDirect pages. You need:

1. an **API key** (free): https://dev.elsevier.com/ → "I want an API key", created while you are
   on your university's network;
2. the key in `~/MoukhlijMatExtract/.env` (or **API keys…** in the window): `ELSEVIER_API_KEY=...`;
3. to run from the **university network or VPN** — the API only returns full texts for the
   institution the key belongs to — or to ask Elsevier for an **institutional token**
   (`ELSEVIER_INSTTOKEN=...`), which lets the key work from anywhere.

Run `python -m mme.web --check` to see exactly what your key can do
(key accepted? full text as XML? as PDF?). Elsevier limits use to non-commercial text mining and to
a weekly quota; when the quota or the key is refused the Elsevier source is switched off for the
rest of the run. Without a key, Elsevier papers can only come from open-access copies.

**Not on the university's network, and no institutional token?** Then closed Elsevier papers are not
downloaded — every open copy still is. Each refused paper says *not entitled*, and the end of the
download says how many there were and why. They are not given up on: a refusal for where the request
comes from does not count as a failed try, so the next **3 · Download**, from campus or the VPN, asks
again. A one-page PDF from Elsevier (what its API sends when the subscription does not cover a paper)
is refused, never saved as the paper.

## Wiley

Wiley's web pages turn scripts away, also for open-access articles; its text-and-data-mining API
is the way it offers instead. Sign in at
https://onlinelibrary.wiley.com/library-info/resources/text-and-datamining, accept the agreement,
and put the token in `~/MoukhlijMatExtract/.env`: `WILEY_TDM_TOKEN=...`. It fetches Wiley's open-access articles from
anywhere and the subscribed ones from your university's network, at no more than 60 requests in
10 minutes: the program sends one every 10.5 seconds (about 340 an hour), counted over all its windows and commands. The
other papers are not held up: a Wiley paper whose turn has not come is looked for at the other sources, then comes back
to Wiley. If Wiley still answers “too many requests”, it is left alone for 10 minutes, then asked again. `--check` tells you whether the token works.

## Good citizenship

Every service is used through the interface it offers to programs, with your contact address in
the User-Agent when you give one. Requests are spaced per host (arXiv: 3 s for its API; 15 s
between PDF downloads, as its `robots.txt` asks of generic crawlers — `Crawl-delay` is obeyed for
every site). Semantic Scholar allows 1 request per second, cumulative across all its endpoints: every request to
it (the search, the download's lookups and its batch of DOIs, the abstracts, Fetch DOIs, a retry) waits its turn in
`~/MoukhlijMatExtract/.rate_limits/`, shared by every window and command running at once, so that together they ask
at most once every 1.1 s (`ratelimit.py`). Requests are retried with back-off, and `robots.txt` is honoured for every file or page, as RFC 9309
reads it (its `*` and `$` wildcards, the longest rule winning); a service
that keeps answering "too many requests" is left alone for the rest of the run. Nothing here
bypasses a paywall, a login, a bot check or a refusal, and shadow libraries (Sci-Hub and the like)
are not used and cannot be added as a source: they hand out papers without the right to. Papers
with no legal copy stay a manual step — your library, an inter-library loan, or a request to the
authors.

## Papers to download by hand

Not every paper can be downloaded by a program. Many publishers' sites (MDPI, Wiley, ACS, RSC,
ChemRxiv…) answer a program's download with HTTP 403, even for an open-access paper, while a person in a
browser gets it; that answer is respected. Instead, every download step lists **every paper it could not
get** in `to_download_by_hand.csv` (in the papers folder), the ones you can get at once first:

| Column | What |
|---|---|
| `doi`, `title`, `year`, `journal` | The paper |
| `open_access` | `gold`, `diamond`, `hybrid`, `bronze`, `green`, `closed` or `unknown` |
| `reason` | Why it has no PDF yet (below) |
| `what_to_do` | What can be done about it |
| `link` | `https://doi.org/<doi>`: the article's page at its publisher |
| `detail` | What each source answered |

| Reason | What to do |
|---|---|
| Site refuses programs | Open the link in your browser and save the PDF into `by_hand/` |
| Subscription needed | Run "3 · Download" on the university's network (campus or VPN), or get it by hand |
| No open copy found | Get it by hand: the publisher's page, your library, or the authors |
| Not found at the sources | Tried again by the next download; or get it by hand |
| Site busy or not answering | Nothing: the next download tries it again by itself |

**In the window**, the result of a download says how many papers it missed; its button *Papers not
downloaded (N)…* opens the window *Papers not downloaded automatically*: how many and why, the papers themselves (double-click one to open its page in your
browser; select several and press *Open in browser*, or *Copy the links*), and buttons to open the list
and the `by_hand/` folder. It lists the papers of every download so far.

Open a link, save the PDF into the **`by_hand/`** folder of the papers folder under any name, and run
"3 · Download" again. Each PDF there is taken in when:

1. a DOI of the list is printed on its first two pages or in its metadata, or is its file name
   (`10.3390_batteries9020137.pdf`), and
2. its first pages carry the paper's title.

It is then moved into `downloaded papers/` under the paper's name, with the same provenance record as a
downloaded paper: `source_service` = "by hand (the article's page, in a browser)", `source_url` = its
link, its license, the date and its SHA-256. It counts as a legal copy from then on, in the database
and in the evaluation. A PDF that matches nothing stays in `by_hand/`, and the log says why. The list
shrinks as the PDFs come in, and is removed once it is empty.

## Known limitations

- **The web project reads only what it may.** A paper with no open copy (and, for Elsevier or
  Wiley, no key or no entitlement from where you run) is marked `closed` and needs a manual PDF.
  Many publishers' servers answer a scripted download of even an open-access paper with 403; that
  is respected, and another lawful copy is the way round it: the publisher's API (with its free
  key), PubMed Central, a repository, a preprint. If Elsevier's API only returns a paper as XML,
  it is not extracted yet — a reader for it is the next step.
- **Screening works from the title and abstract**, so a paper whose abstract does not mention the
  property is not proposed (the `why` column shows what scored). Reviewing the list is the
  safeguard; `--yes` removes it. CORE's search reads full texts, so it finds some of those papers.
- **J-STAGE's PDFs are closed to programs** (its robots.txt says so): a J-STAGE paper is found, but
  its copy has to come from another source or by hand.

## Tests

```bash
python -m pytest mme/web          # from the root of the source code
```

They run offline: every network call is answered by a fake session. `tests/test_gui.py` builds the
window (transparent, on a made-up database and ledger) and drives it; without a screen those tests
are skipped.
