# mme/app/make_commands.py
"""Every command of the project explained: what it does, why and when to use it, an example, its options. Each has two
forms: `make …`, in the folder of the source code, and `mme …` (INSTALLED), for the program installed with pip, from any
folder.

The Process flow shows each command on the step it belongs to (process_flow.py), and the Manual lists them all
(manual.py). Every target of the Makefile is explained here (a test checks it), so neither falls behind the Makefile."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Tuple

# ------------------------------------------------------------------------------------------------ the stages
# (key, title, what the stage is for, colour light, colour dark): the colours are the categorical slots of the
# validated palette; each stage is also named in words wherever its colour shows. The Process flow has the same ones.
STAGES = (
    ("setup", "1 · Set up", "Install the program once, check it works, open it.", "#2a78d6", "#3987e5"),
    ("build", "2 · Build the database", "Turn papers — your own PDFs or legal copies found on the web — into tables.",
     "#eb6834", "#d95926"),
    ("use", "3 · Use the database", "Rank the materials, classify them, prepare datasets for machine learning.",
     "#1baf7a", "#199e70"),
    ("measure", "4 · Measure the accuracy", "How right is the extraction? From your database: annotate, score, compare.",
     "#6250d6", "#9085e9"),
    ("share", "5 · Share and publish", "From your database: the dataset for Zenodo, every figure of the article.",
     "#e34948", "#e66767"),
    ("care", "Look after the project", "Documentation, versions, tidying, each command's own help.",
     "#6b7280", "#9ba3ad"),
)
STAGE = {key: (title, about, light, dark) for key, title, about, light, dark in STAGES}


@dataclass(frozen=True)
class MakeCommand:
    target: str
    stage: str
    what: str
    why: str
    example: str = ""
    options: str = ""

    @property
    def command(self) -> str:
        return self.example or f"make {self.target}"

    @property
    def installed(self) -> str:
        """The same with the program installed with pip; "" when it needs the source code."""
        return INSTALLED.get(self.target, "")


# target -> the same command of the installed program (a test checks that each exists, with its options).
INSTALLED: Dict[str, str] = {
    "gui": "mme gui",
    "app": "mme gui --install-app",
    "local": "mme local",
    "local-gui": "mme local gui",
    "local-rebuild": "mme local --rebuild",
    "local-cathode": "mme local --domain cathode --input LocalExtraction/papers_cathode "
                     "--output LocalExtraction/output_cathode",
    "local-anode": "mme local --domain anode --input LocalExtraction/papers_anode "
                   "--output LocalExtraction/output_anode",
    "web-check": "mme web --check",
    "doi": "mme dois --count 200",
    "web": "mme web",
    "web-gui": "mme web gui",
    "web-fetch": "mme web --stage fetch",
    "web-extract": "mme web --stage extract",
    "web-dois": "mme web --dois",
    "web-cathode": "mme web --job configs/cathode/cathode.yaml",
    "web-anode": "mme web --job configs/anode/anode.yaml",
    "update": "mme web update",
    "coverage": "mme web coverage",
    "source-pdfs": "mme web pdfs",
    "rank": "mme rank",
    "rank-gui": "mme rank gui",
    "rank-cathode": "mme rank --domain cathode --source WebScraping/web_output_cathode "
                    "--out SelectingTopMaterial/results_cathode",
    "rank-anode": "mme rank --domain anode --source WebScraping/web_output_anode "
                  "--out SelectingTopMaterial/results_anode",
    "classify": "mme classify",
    "classify-gui": "mme classify gui",
    "ml-export": "mme ml-export --family garnet --target Ea",
    "ml-gui": "mme ml-export gui",
    "eval-sheet": "mme eval sheet --papers 60",
    "eval-score": "mme eval score",
    "eval-agree": "mme eval agree a.xlsx b.xlsx",
    "eval-benchmark": "mme eval benchmark",
    "eval-gold": "mme eval gold",
    "eval-reference": "mme eval reference",
    "commands": "mme commands",
    "manual": "mme help",
    "version": "mme --version",
    "gui-help": "mme gui --help",
    "local-help": "mme local --help",
    "local-gui-help": "mme local gui --help",
    "web-help": "mme web --help",
    "web-gui-help": "mme web gui --help",
    "doi-help": "mme dois --help",
    "rank-help": "mme rank --help",
    "rank-gui-help": "mme rank gui --help",
    "classify-help": "mme classify --help",
    "classify-gui-help": "mme classify gui --help",
    "eval-help": "mme eval --help",
    "mme-help": "mme --help",
}


def _help(target: str, of: str) -> MakeCommand:
    return MakeCommand(target, "care", f"Prints every option of {of}, as its --help does.",
                       f"To see what {of} can do before running it, without opening the manual.")


COMMANDS: Tuple[MakeCommand, ...] = (
    # 1 · Set up
    MakeCommand("install", "setup", "Creates the virtual environment .venv/, installs the requirements and the program. "
                "The first extraction downloads the English language model (spaCy) by itself.",
                "The first command on a new computer: every other command runs inside .venv/, apart from the rest of "
                "your Python.", "make install"),
    MakeCommand("install-locked", "setup", "The same as make install, with the exact package versions of "
                "requirements.lock.",
                "When a newer package breaks something: these are the versions the program was developed with.",
                "make install-locked"),
    MakeCommand("test", "setup", "Runs every test of the project (about 2,300).",
                "After installing or after an update: a failing test tells you something is broken "
                "before your data does.", "make test FAST=1", "K=<words> TESTS=<files> VERBOSE=1 FAST=1 ARGS=…"),
    MakeCommand("hooks", "setup", "Turns on the git hook of .githooks/: every git push first runs every test, and "
                "stops if one fails (git push --no-verify skips it).",
                "Once per clone, for whoever changes the code: a change that breaks a test never reaches GitHub.",
                "make hooks"),
    MakeCommand("demo", "setup", "Runs the worked example: two open-access papers through every step, into "
                "resources/examples/output/.",
                "To see the whole pipeline work in a minute, and to check your installation gives the expected "
                "values.", "make demo"),
    MakeCommand("gui", "setup", "Opens the main window: one button per part of the pipeline.",
                "The easiest way to use everything: no option to remember, every step explained on screen.",
                "make gui", "GUI_OPTS=--install-app"),
    MakeCommand("app", "setup", "Adds MoukhlijMatExtract, with its own name and icon, to the programs of the computer: "
                "Applications (macOS), the Start menu and the Desktop (Windows), the applications menu (Linux).",
                "To start the program like any other, without a terminal.", "make app"),
    # 2 · Build the database — your own PDFs
    MakeCommand("local", "build", "Extracts the PDFs of LocalExtraction/papers into a database "
                "(LocalExtraction/local_output): materials, activation energies, conductivities, diffusion "
                "coefficients, with the page and sentence of each value.",
                "When you already have the papers: put the PDFs in the folder and run it. Only new or changed PDFs are "
                "read again.", "make local WORKERS=4",
                "INPUT= OUTPUT= WORKERS= OFFLINE=1 REBUILD=1 DOMAIN=electrolyte|cathode|anode"),
    MakeCommand("local-gui", "build", "The local extraction in its window, with progress and the results.",
                "The same as make local, when you prefer to see the papers go by.", "make local-gui"),
    MakeCommand("local-rebuild", "build", "Extracts every PDF again; the present database is kept in "
                "previous_<date>/.",
                "After updating the program: the new rules apply to every paper, and the old results stay to compare.",
                "make local-rebuild"),
    MakeCommand("reread", "build", "Reads the sentences of a database again with today's rules, into a copy; no PDF is "
                "needed.", "After updating the program, when the PDFs are gone: compare the copy, then accept it.",
                "make reread DATABASE=WebScraping/web_output"),
    MakeCommand("local-cathode", "build", "Extracts LocalExtraction/papers_cathode into output_cathode, with the "
                "cathode rules.", "Cathode papers kept apart from the electrolytes, each with its own database.",
                "make local-cathode"),
    MakeCommand("local-anode", "build", "Extracts LocalExtraction/papers_anode into output_anode, with the anode "
                "rules.", "Anode papers kept apart, in their own database.", "make local-anode"),
    # 2 · Build the database — from the web
    MakeCommand("web-check", "build", "Tests the setup of the web part: the network, the API keys, the folders.",
                "Before a long web run: a missing key or a blocked network is found in seconds, not after an hour.",
                "make web-check", "JOB= PROBE_DOI=<an Elsevier DOI>"),
    MakeCommand("doi", "build", "Asks the scholarly databases for the DOIs of papers matching the job's keywords and "
                "saves them in a DOI list.",
                "To build the list of papers to retrieve, from your keywords, before downloading anything.",
                "make doi COUNT=200 JOB=configs/electrolyte/garnet.yaml",
                "COUNT= JOB= MAX= OUT= REFRESH=1 NO_EXPAND=1 KEYWORDS='…'"),
    MakeCommand("web", "build", "The whole web run: search (keywords and DOIs), your review of the papers, the "
                "download of the legal open copies, the extraction into WebScraping/web_output_<job>.",
                "To build a database from the literature without collecting the PDFs yourself — only legal copies "
                "(open access, publisher APIs with your keys).", "make web JOB=configs/electrolyte/garnet.yaml",
                "JOB= OUTPUT= WORKERS= STAGE= YES=1 LIMIT= DOIS= REFRESH=1 REBUILD=1 SNOWBALL=1 UPDATE=1"),
    MakeCommand("web-gui", "build", "The web run in its window: the job, the review, the downloads, the results.",
                "The same as make web, step by step, with the papers to approve shown on screen.", "make web-gui"),
    MakeCommand("web-fetch", "build", "After the review: downloads what you approved, then extracts it.",
                "To continue a run you stopped after reviewing the papers.", "make web-fetch JOB=configs/electrolyte/garnet.yaml"),
    MakeCommand("web-extract", "build", "Only extracts the PDFs already downloaded.",
                "After adding PDFs by hand, or after updating the program (with REBUILD=1).",
                "make web-extract JOB=configs/electrolyte/garnet.yaml REBUILD=1"),
    MakeCommand("web-dois", "build", "Only the saved DOI list: checked, those on topic downloaded and extracted.",
                "When you have a DOI list (from make doi or from a colleague) and want exactly those papers.",
                "make web-dois DOIS=WebScraping/Fetch_DOIs/dois.csv"),
    MakeCommand("web-cathode", "build", "The whole web run for cathodes (configs/cathode/cathode.yaml → web_output_cathode).",
                "A cathode database from the literature, apart from the electrolytes.", "make web-cathode"),
    MakeCommand("web-anode", "build", "The whole web run for anodes (configs/anode/anode.yaml → web_output_anode).",
                "An anode database from the literature.", "make web-anode"),
    MakeCommand("update", "build", "Every job run before, searched again for what was published since. With ALL=1, "
                "every job never run too: the whole literature of every family and domain in one command.",
                "To keep a database up to date: run it every month or so; only the new papers are downloaded. "
                "ALL=1 YES=1 builds the largest corpus the program can.",
                "make update YES=1"),
    MakeCommand("coverage", "build", "How far each job's papers went — found, downloaded, extracted — by publisher, "
                "into WebScraping/coverage/.",
                "To see what is missing and why (paywalled, refused, not found), and to report it in the article.",
                "make coverage"),
    MakeCommand("source-pdfs", "build", "Puts the PDFs behind a ranking in one folder: copied, or downloaded again from "
                "the legal sources when they were deleted.",
                "To check the best materials in their papers, and to keep those papers.",
                "make source-pdfs LIST=SelectingTopMaterial/results/values.csv TOP=20"),
    # 3 · Use the database
    MakeCommand("rank", "use", "Ranks the materials by activation energy and sorts them into classes (Superionic, "
                "Performant, Acceptable, Rejected), one ranking per mobile ion and transport component.",
                "To find the best candidates in the database, with the evidence behind each rank.",
                "make rank COMPONENT=bulk TOP=20",
                "SOURCE= OUT= CRITERIA= POLICY= ORIGIN= ATTRIBUTION= COMPONENT= ION= ELEMENT= TOP= KIND= FORMAT= …"),
    MakeCommand("rank-gui", "use", "The ranking in its window, with the filters and the table.",
                "The same as make rank, when you want to try filters and look at the result at once.", "make rank-gui"),
    MakeCommand("rank-cathode", "use", "Ranks the cathode database with the cathode criteria.",
                "Cathodes are judged on other properties than electrolytes.", "make rank-cathode"),
    MakeCommand("rank-anode", "use", "Ranks the anode database with the anode criteria.",
                "Anodes have their own criteria too.", "make rank-anode"),
    MakeCommand("classify", "use", "Classifies the materials by crystal family (garnet, NASICON …) and chemical family "
                "(oxide, sulfide …), then by property, mobile ion, type and origin: one table per branch.",
                "To compare like with like — a garnet's bulk activation energy with other garnets' — and to make the "
                "families the ML datasets are built from.", "make classify FORCE=1", "SOURCE= OUT= FORCE=1"),
    MakeCommand("classify-gui", "use", "The classification in its window, with the tree of branches and the flow.",
                "To browse the families and open any branch's table.", "make classify-gui"),
    MakeCommand("ml-export", "use", "Prepares a dataset for machine learning — one family, one property, one type, one "
                "origin, quality filters — into “Ready for ML/”.",
                "To train a model on clean, comparable values, each measurement counted once, with a datasheet that "
                "says how it was made.", "make ml-export FAMILY=garnet TARGET=Ea COMPONENT=bulk ORIGIN=experimental",
                "FAMILY= TARGET= COMPONENT= ORIGIN= ATTRIBUTION= KIND= TEMPERATURE= KEEP_DUPLICATES=1 …"),
    MakeCommand("ml-gui", "use", "The ML datasets window: family → property → type → origin → filters → Generate.",
                "The same as make ml-export, step by step, with the number of values kept shown as you choose.",
                "make ml-gui"),
    # 4 · Measure the accuracy
    MakeCommand("eval-sheet", "measure", "Draws papers at random and writes the workbook to annotate "
                "(Evaluation/annotation.xlsx): every value extracted, to mark correct, partly or wrong, and a sheet "
                "for the values missed.",
                "The start of any accuracy figure: a journal will ask how often the extraction is right.",
                "make eval-sheet PAPERS=60", "SOURCE= PAPERS= SEED= OUT= FORCE=1 ALL_PAPERS=1 NO_DOWNLOAD=1 ANY_SUBJECT=1"),
    MakeCommand("eval-score", "measure", "Precision, recall, F1 and accuracy per property, with 95 % intervals, and "
                "the errors, from the annotated workbook.",
                "The accuracy of the extraction, to report — and to measure again after changing the program.",
                "make eval-score", "GOLD= SOURCE= OUT= SEED= PREDICTIONS='…'"),
    MakeCommand("eval-agree", "measure", "The agreement of two annotators who annotated copies of one workbook "
                "(Cohen's kappa).",
                "Shows the reference values do not depend on one person's judgement — reviewers ask for it.",
                "make eval-agree FIRST=a.xlsx SECOND=b.xlsx"),
    MakeCommand("eval-benchmark", "measure", "MoukhlijMatExtract against a keyword baseline and other tools "
                "(ChemDataExtractor, an LLM …) on the same annotated papers, with a table and a figure.",
                "A method paper must show it beats simpler methods and existing tools, on the same data.",
                "make eval-benchmark TOOL='ChemDataExtractor=cde.csv'",
                "GOLD= TOOL='NAME=file.csv …' NO_BASELINE=1 SOURCE= OUT= SEED="),
    MakeCommand("eval-gold", "measure", "Packages the annotated papers as a public gold-standard dataset: the values, "
                "the papers, the guide, the agreement, a datasheet, .zenodo.json.",
                "Others can score their tools on your reference set — a citable contribution of its own.",
                "make eval-gold SECOND=b.xlsx", "GOLD= SECOND= NAME= OUT="),
    MakeCommand("eval-reference", "measure", "Recall against curated databases (OBELiX, Liverpool), on their own "
                "papers.",
                "A second, independent accuracy figure that needs no annotation by hand.", "make eval-reference",
                "AGAINST= DB= NO_FETCH=1 LIMIT= REFRESH=1 WORKERS= PREDICTIONS="),
    # 5 · Share and publish
    MakeCommand("paper", "share", "Makes every table and figure of the article again from the data, with the "
                "environment recorded (environment.json) and RESULTS.md, into paper/.",
                "One command makes them all from your own data. Run it again when the data change.",
                "make paper", "DATA= GOLD= TOOL= OUT="),
    # Look after the project
    MakeCommand("lock", "care", "Writes requirements.lock: the exact package versions of this environment.",
                "After updating the packages: it records the versions that work.", "make lock"),
    MakeCommand("commands", "care", "Rewrites docs/COMMANDS.md: every command with all of its options.",
                "After changing an option: the documentation stays exact.", "make commands"),
    MakeCommand("manual", "care", "Prints every command at a glance, with the typical runs (= mme help).",
                "A quick reminder in the terminal.", "make manual"),
    MakeCommand("dictionary", "care", "Rewrites docs/DATA_DICTIONARY.md: every column of the database.",
                "After changing the database's columns: what each column means stays documented.", "make dictionary"),
    MakeCommand("version", "care", "Prints the version of MoukhlijMatExtract.",
                "To cite the exact version, or to report a problem.", "make version"),
    MakeCommand("clean", "care", "Removes every __pycache__ folder.", "Tidying; harmless, nothing of yours is touched.",
                "make clean"),
    MakeCommand("help", "care", "Lists every make command with its options.", "The reference in the terminal.",
                "make help"),
    _help("gui-help", "the main window (mme-gui)"),
    _help("local-help", "the local extraction"),
    _help("local-gui-help", "the local extraction's window"),
    _help("web-help", "the web run"),
    _help("web-gui-help", "the web window"),
    _help("doi-help", "the DOI search"),
    _help("rank-help", "the ranking"),
    _help("rank-gui-help", "the ranking's window"),
    _help("classify-help", "the classification"),
    _help("classify-gui-help", "the classification's window"),
    _help("eval-help", "the evaluation commands"),
    _help("mme-help", "the mme command"),
)
BY_TARGET: Dict[str, MakeCommand] = {c.target: c for c in COMMANDS}
