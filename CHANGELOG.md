# Changelog

All notable changes to MoukhlijMatExtract are recorded here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## After the tag `v1.0.0` (January 2027)

The version stays 1.0.0. This is on GitHub's `main`, which the install command of the README takes.

- **The activity log, in every window.** One look in Local extraction, Web scraping, Classification, Ranking, ML datasets and Evaluate…
  (the last four had none). Each line has its time, a word in colour (STEP, DONE, INFO, NOTE, WARNING, ERROR) and a bar of that
  colour at its left edge; a step is a band across the log, a warning or an error a tinted row. Three buttons above count the
  lines, the warnings and the errors, and show the warnings or the errors alone. Each text is readable on its row in the light and the dark
  appearance (contrast of 4.5 or more).
- **Larger windows.** The five parts, the main window and Evaluate… open larger, as far as the screen allows.
- **The first message of the main window** also lists the commands no window runs (`mme-web update`, `mme-web pdfs`, `mme-eval
  benchmark`, `gold` and `reference`), with a button to Manual → Commands, where every command is explained. It stays 15 seconds instead
  of 7, to be read; the pointer on it still holds it, and ✕ closes it.
- **Manual → Commands** begins with those commands, and says for each command where the same is done in the windows. So does
  `docs/COMMANDS.md`.
- **Verify tab: “Arrhenius plot…”**, at its top right, opens the window that reads an activation energy from an Arrhenius plot. It was
  “Digitize a plot…”, under the details, where nobody found it. When the PDFs are not in their folder, the window now says so, and
  where to put them, instead of staying empty.
- **API keys window, NASA ADS:** its button opens the token page of SciX, the site ADS became in November 2026. An ADS account works there.
- **API keys window:** the button of The Lens, BASE, MPDS and the ICSD says “How to get access ↗”, no longer “Get a free key ↗”: they take a
  subscription, a licence or a registration.
- **A refused API key:** the message says first that a new key may not be active yet. IEEE, for one, reviews each request.
- **The `mme` command works without Tk**, as on a new Ubuntu: it stopped with an error. Only the windows need Tk.
- **Python 3.14 and 3.15.** python.org gives 3.15 and Ubuntu 26.04 gives 3.14: the install command was refused on both, as MME took 3.11
  to 3.13 only. The README also has the commands of Windows, which are not those of macOS and Linux.
- **One command installs everything.** The English language model is not on pip, and had to be installed by a second command: without it no
  extraction started. The first extraction now downloads it by itself (13 MB, once), checked against its fingerprint. A computer without
  internet takes the file put in `~/.moukhlijmatextract/extras`.
- **Scanned pages without Tesseract.** They gave nothing on a computer where the program Tesseract was not installed. The one inside PyMuPDF
  now reads them, column by column; its English data comes by itself (4 MB, once). The program Tesseract, when it is there, still reads
  them, a little better.
- **Fixed, Classification:** “Show the crystal structures” and “Show the structure families”, on the card of the result, opened the tab before the one
  they name.
- **One PDF that cannot be opened no longer stops the others.** A PDF held by another program, or in a cloud folder and not downloaded,
  or a folder whose name ends in “.pdf”, ended the whole extraction with an error. The PDF is now recorded as failed, with the reason,
  and tried again next time.
- **Posters and other large scanned pages** are read at a size the memory holds: an A0 page took gigabytes and minutes.
- **A damaged PDF no longer fills the terminal** with the PDF reader's own error lines. What is wrong with the file is said in one line.
- **The first command of a new user said nothing** of what it did, in a terminal: neither its progress nor what went wrong. Nor did the
  first one after an update.
- **A PDF cut short, or protected by a password, is said as such.** One cut after its first pages can still list them all: it entered
  the database as a paper read in full, without the values of its other pages. One with a password failed with “'NoneType' object has no
  attribute 'get'”. Both are now listed as damaged, with what to do.
- **A folder without a PDF** is said to have none, also when it holds a folder whose name ends in “.pdf”.
- **Small screens.** On a laptop whose text is enlarged to 150 %, or a screen of 1024 × 768, some buttons and fields were cut, or not
  shown at all: “PDFs read at once”, “Summary…”, “Find a material”, the verdicts of the Verify tab; and the lists of Classification
  showed no row. What does not fit beside now goes on a line under it, and every list keeps some rows.
- **A full disk, or a folder that may not be written, is said in one sentence** with what to do, in the terminal and in every window, in
  place of a Python error. It is found before the first paper is read or downloaded: papers were read for nothing, and a download on a
  full disk asked for every paper of its list, and each one lost a try.
- **A job file mistyped is said with its line,** and one that is missing in plain words, in place of a Python error. The keys (`.env`),
  the job files and the lists of DOIs are read whatever program saved them: Notepad and PowerShell on Windows, or Excel in French or
  German, with semicolons between the columns (a list of DOIs saved so lost the details of its papers). A damaged line in `.env` is
  passed over: it stopped every command.
- **Pages without a full stop** (raw data, long lists, a table in the text) are read in pieces: a few of them could keep the reading
  busy for hours.
- **The windows answer at once while a large database is read.** Local extraction opened on a database of 30,000 papers stayed still for
  5 seconds (longer on a slow computer): each of its thousands of small layout steps waited for the thread that reads the files. It now
  takes about 1 second, and Web scraping opens in half the time. A font released by a working thread could also make that thread and the
  window wait for each other.
- **The sample of the evaluation leaves out the papers already read.** Those the extraction rules were written or checked with make the
  extraction look better than it is: list them in `Evaluation/papers_already_read.txt`, a file name or a DOI on each line, and they are
  never drawn. The window and the workbook say how many there were. It was a script to run by hand before the draw.
- **The source folder holds what a user needs.** Gone: the script that made an article's tables and figures again (`make paper`; it
  stays in the tag `v1.0.0`), the second list of packages (`requirements.txt`, `requirements.lock`, `make install-locked`, `make lock`:
  `pyproject.toml` says what is needed, once), the git hook, the sources of the icon and the forms of GitHub and Zenodo. What pip
  installs is the same: it never had them.
- **The small “Please wait” window was an empty box** once MME had been open for hours on a Mac: macOS no longer drew it. It is now seen
  only once its text and its wheel are drawn; when they are not, it is closed and a new one takes its place within a second.
- **A window is seen once all of it is there.** The main window, and each part, showed an empty box first, for a second on this Mac. And
  the results are read once the window is drawn, not while it is: on a database of 30,000 papers, Web scraping answers 0.7 seconds after
  the click instead of 2. It also read them twice at the same time: its line of results is there after 3 seconds instead of 5.
- **No log at the bottom of the windows any more.** Web scraping, Local extraction and ML datasets had a small one under their tabs: the
  tabs take its place. Everything it said is in the Activity tab, which ML datasets now has too. With two windows at work, each Activity
  tab holds the lines of its own step only.
- **The content takes the room of the windows.** Thin borders (6 pixels, where there were up to 47), the list of each tab from one edge
  of the window to the other, one line for the title. In Web scraping the list had 28 % of the window; it has 52 %. “⇄ Flow” is in the
  title band, at its right, instead of over the content.
- **The main window** opens as tall as what it holds, at once and on any screen: it opened too tall and shrank in steps, or kept an empty
  strip at its bottom. “Webscraping settings…” and “AI opinion…” have no such strip either.
- **Manual:** its texts use the whole width of the window.
- **Nothing cut in the smaller windows:** “Rows per page” in the CSV files, what the Materials Project check said of each material, the
  last lines of the search settings in a narrow window, and “Delete selected” under the Arrhenius plot. The texts of the API keys use
  the whole width. And no window can be made so small that its buttons go out of it: eight of them could.
- **Ranking** shows the policy it will use as soon as its window opens: the box stayed empty until Rank was pressed.
- **Summary… and Tracking… no longer keep the computer busy** while their window is open on a large job. Each count of a job of 290,000
  papers takes 7 seconds, and began again 5 seconds later; it now waits ten times as long as it took. “⟳ Refresh” still counts at once,
  and a small job is followed every few seconds as before.

## [1.0.0] — 2027-01-01

The one version of MoukhlijMatExtract, frozen on GitHub as the tag `v1.0.0`. Anyone installs it and works on their own papers. The
sections below, by date, are the work that led to it.

### Names in words and liquid electrolytes (January 2027)
- **Compounds named in words.** “Lithium lanthanum zirconate”, “lithium cobalt oxide”, “lithium titanate”, “lithium
  hexafluorophosphate”: more than 200 names of solid electrolytes, cathodes, anodes and salts are read as their formula. Nine were
  before. A name the paper explains (“lithium scandium phosphate (Li3Sc2(PO4)3)”) is learnt for that paper. β- and β″-alumina are no longer
  read as Al2O3.
- **Liquid electrolytes.** A value of “1 M LiPF6 in EC/DMC”, “2 M ZnSO4” or “[EMIM][TFSI]” is named so after “no formula”, and is not
  given to the salt, nor to the solid it is compared with.
- **Electrodes.** A diffusion coefficient “in graphite”, “in hard carbon” or “in silicon” is that element's. SnO2, MoS2, TiS2, carbon and a few
  more are marked as electrodes in a database of electrolytes.

### Values without a formula (January 2027)
- **Every value is kept.** A value whose material the paper gives no formula for (“the SPE”, “sample SN5”) has “no formula” as its
  material, in `unassigned_values.csv`. The jobs dropped them (`extract.require_material`): that setting is gone, and a job file
  that still has it is read as before. They are never ranked or classified, as they have no composition. A paper kept five of them
  at most for a property; it keeps all of them (up to 100, a guard against a table read wrongly).
- **Evaluate….** These values are in the Values sheet, last of each property, to be judged like the others. The report gives the
  precision of the values with a formula, the only ones ranked, apart from theirs.
- A database made before is given the column by itself. The values its articles lost come back only when those are extracted again.

### Tables (January 2027)
- **Columns of a table printed without lines.** A name wider than its column (“−log σ (S·cm−1)” over “2.66”) joined two columns, so
  that “0.03 2.66” gave 0.03 S/cm, the composition. Each column is now read alone, with its whole name, and the title of the
  next section (“3.4. Chemical Stability …”) is no longer a row. Of the 100 tables of 167 papers, 44 changed, most
  of them because their header was empty.
- **Logarithms.** “2.66” under “−log σ (S·cm−1)” is 0.00219 S/cm. “log(σT)” and “(log scale)” give no value.
- **A power of ten in the header.** “4.96” under “σ (×10−4 S cm−1)” is 0.000496 S/cm. Such columns gave nothing, or 4.96 S/cm when
  the power stood outside the brackets. A power cut off (“5.98 × 10”) gives no value, and one whose minus sign the PDF does not
  name (“1.2 × 10 (cid:0) 6”) is read.
- **Two numbers in a cell.** “84 0.34”, a density then an energy, gives no value: nothing says which one it is.

### A full review: what was wrong, slow or not checked (December 2026)
These change what an extraction reads.
- **The material of a value.** A value named beside a salt, a class of materials, a composite with a polymer, the
  examples of a class or the other side of a comparison is no longer given to it: it is kept without a material
  (`unassigned_values.csv`). Of the 92 values this changes in 408 papers, 88 had a wrong material and 2 the right one.
- **Materials named in passing.** A value is no longer given to what a sample does not hold (“without residual LiBr”), to an
  impurity, a crucible, a compound it only resembles, or the salt of a solution. In “A is more conductive than B (0.78 vs. 0.11 mS/cm)”
  each number goes to its own compound. “Na3Zr2Si2PO12-0.15Ga” is the Ga-doped sample. A ceramic stays the material of its value when
  the sentence only compares it with polymers, and in “the LLZTO ceramic has …”.
- **What is no ion conductor.** A formula without a metal (HF, CF3, BCF4) is flagged: it is a molecule, a group or an
  abbreviation (“HF”: high frequency).
- **The moving ion.** A dopant is not the ion that moves: Al3+ in Li1.3Al0.3Ti1.7(PO4)3 counts only when the sentence says that it
  migrates. The ion of a fluoride without lithium or sodium is F−, that of a ceria or a zirconia with a trace of lithium O2−.
- **Cited values, energies of a reaction.** “Published barriers” and a citation after the full stop (“0.45 eV. 23”) make a value
  `cited`; the energy of a hydration, an oxidation or a dissociation is marked “(of a reaction)”.
- **Impossible formulas.** “LiLaNbO53212”, whose subscripts a table printed after its letters, is Li5La3Nb2O12, and “Li7La3Zr2012” is
  Li7La3Zr2O12: a formula that counts atoms no compound has is restored when one reading alone balances in charge, else it is no
  material (“NaLaCl493518”, the number of a grant). Large cells that balance (Mg150Cl300) stay.
- **Energies by the paper's title.** When a sentence does not say what its activation energy is of, a title on hydrogen release, catalysis,
  luminescence or the rotation of an anion does; not one that names the transport of ions.
- **Reading a database again** (`python -m mme.extraction.reread`) applies all this without the PDFs, except the dopant hung on a formula.
- **A structure few papers state (classification).** ZrO2 was “amorphous” because of 2 of its 72 papers, LiBH4 “layered” because of 2
  of 83. A family now counts from more than a tenth of a material's papers, a glassy state from more than a fifth and only when
  fewer papers describe a crystal; a structure measured in Materials Project or COD comes first (Al2O3 is corundum).
- **Doped samples.** A value of a doped sample is no longer stored under its parent compound when its sentence says it is doped:
  “tantalum-doped cubic LLZO”, “LLZO doped with Al and Mg”, “1.46 mS/cm through Ga doping”, lists with “respectively”. It
  goes to `Ga-doped Li7La3Zr2O12`, to the sample's own formula when the sentence writes it, or to no material when the
  sentence does not say doped with what. `python -m mme.extraction.reread` does the same in a database that exists, without
  the PDFs (`docs/LIMITATIONS.md` says how far to trust it).
- **Numbers.** A power of ten whose × a table lost (“5.6 10-8” under S/cm) is read as 5.6 × 10⁻⁸; a pre-exponential
  factor in S/cm is no conductivity; the errors of a model (“MAEs of 15 meV”) and each number of “by 0.24 and 0.17 eV”
  are no activation energies. “VCr” and “VBr” are vacancies, not compounds.
- **Formulas.** A share of the variable is counted: `O11.5+x/2` was read as `O11.5+x`, or cut the formula short. The hyphen
  U+2010 of Wiley's and other publishers' texts is read as the usual one: `Li2+xZr1‐xInxCl6` was read as `Li2+xZr`. Of the
  25,428 sentences of a database, 60 give other formulas; papers read from their XML gain the most.
- **Sections.** A line of text that begins like the title of a section is no longer taken for one.

Physics.
- **A verdict on every value that can be judged:** `agrees`, `unusual` or `disagrees` with the conductivity, the energy
  or the diffusion coefficient its paper gives for the same material (`physics_check` of the ranking, and the Verify
  tab). `python -m mme.extraction.physics` says how many values could be judged, and which lie far from the same material
  in other papers. What the check finds, and what it misses, is measured in `docs/LIMITATIONS.md`.

Speed.
- **Tables of a PDF:** the drawings of a page are read twice as fast, which makes a whole extraction about 15 % shorter (12 PDFs
  in one program: 75 s instead of 88 s), same values. Scanned pages take as long as before.
- **Several PDFs at once** are read by programs of their own: 12 PDFs in 29 s instead of 42 s, same values. A PDF that
  makes its reader end costs that PDF only, no longer the run.
- **Saving:** papers read are on the disk every 50, and merged into the database a tenth of it at a time (500 papers at
  the most). A merge into 29,723 papers takes twenty seconds; it took half a minute, and was done
  every 50 papers.
- **The workbook** of 29,723 papers is written four times faster, and is a tenth larger.
- **Classification:** five times faster on 7,400 papers (7 s instead of 37 s), same files.
- **Web scraping with a long list** (measured on 221,000 papers): the window takes 0.3 GB instead of 2.2 GB, 3 GB after
  a step, and shows the list in 4 s instead of 20 s. The search, the download and the review list go through the papers a
  few at a time (writing `candidates.csv`: 0.09 GB instead of 1.6 GB; reading it: 0.3 GB instead of 2.5 GB). “Download
  at most” looks up the papers it will take, no longer every paper in line.
- **Windows on macOS:** a step that says how far it is no longer keeps half a processor core busy with drawing (now 6 to
  11 %): the window is drawn again when what it shows has changed, and progress lines once a second.
- PyMuPDF no longer loads onnxruntime, which reported its use to Microsoft and could keep the program from ending.

What was missed goes first.
- **Search, download and Fetch DOIs** begin with what the earlier runs missed, every source's. A search refused more than
  six times is no longer given up for 30 days, so `--refresh` is not needed to have it asked again.
- **A source that refuses** rests while the others are asked, and is tried again during the same search. One that says its
  limit is used up until a given time is left alone until then: each of its keywords cost minutes of tries.
- **A paper missed again and again** (a site that turns programs away) comes before the new ones after 1, 2, 4 … 30 days
  only. With “Download at most”, the missed papers take half of the places. A paper closed after three failed tries is
  tried again, and one without a legal copy after 30 days.
- **A key refused** by a source that answered before in the same search is taken for a limit used up, no longer for a wrong key.
- **Fetch DOIs** stopped early no longer loses the list of the searches missed before.

Repaired.
- Two extractions into the same folder, from two programs, no longer lose papers: the second waits for the first, and
  says which program it waits for.
- A crash report never holds an API key.
- A redirect obeys the robots.txt and the pace of the site it leads to, and takes no key there. A robots.txt that failed
  once is asked for again.
- `python -m mme.extraction.reread` follows a value in `database.json` too when its sentence holds a control character the
  PDF left in it: its corrections reached the tables only.
- A decision of the review list beside a title with a line separator (U+2028, U+0085) is read.
- `mme-eval reference` downloads the curated databases again.
- The count of a download ends full (“3 of 3”) when a setting changed meanwhile rejects a paper under way.
- `database.xlsx`: a cell that begins with “=” is text. An equation or a sentence of a paper was stored as a formula
  (972 cells in 29,723 papers).
- Ubuntu: the window of a result no longer changes its width without end, which froze the program.
- The result of a step no longer pushes the timeline out of the progress window on a small screen.

The package.
- Every copy carries `CITATION.cff`. It installs on Python 3.11, 3.12 and 3.13, the versions it is tested on.
- It is installed from its repository.
- `mme/extraction/identity.py` alone says when two rows are of one material. The extraction no longer imports the parts
  built on it, and a test keeps it so.

### The main button of each window (January 2027)
- **What a window is for is seen at once:** its main button is blue, in bold and a little larger, and green while its step
  runs. The four steps of Web scraping, Start extraction, Classify everything, Rank, the Materials Project check, the ML
  dataset, the charts to save, the papers to open in the browser, the five parts in the main window; in Evaluate…, the step
  to take next.
- **Rank is always in view**, right above the ranked materials, with the line that says what the ranking does. It was at the
  end of the settings: below the part shown, one had to scroll to find it.

### Classification and Ranking start when asked (January 2027)
- **Nothing starts as the window opens:** the classification begins with “Classify everything”, the ranking with “Rank”;
  choosing another quantity to rank by no longer ranks either.
- **Evaluate…**, in both windows: the evaluation of the database ticked, the same window and the same Excel file as from
  Local extraction or Web scraping. With several databases ticked, a menu asks which one.
- **Materials Project key…**, in the Ranking window, opens a window of its own to type and save the key, and says what it is for.

### Linux, and the names of the structures (January 2027)
- **Linux: the Options button of the Web scraping window is whole** in the smallest window too. That window can no longer be made
  narrower than its row of buttons, whatever the size of the text, as far as the screen allows.
- **Structure types:** they are named with the matcher that replaces the one pymatgen is removing. Without one, the
  classification says so, and no longer keeps empty names.

### Web scraping: the PDFs in a folder of their own (January 2027)
- **“downloaded papers”:** in the folder of each job (`WebScraping/papers`, `papers_garnet_nasicon` …), the PDFs and the
  files that go with them (`.json`, `.xml`) are in a folder “downloaded papers”. The CSV files, the ledger and `by_hand/`
  stand alone beside it.
- **The jobs there already** are put in order when they are opened: their PDFs are moved, not downloaded or extracted
  again, and `extraction_status.csv` says where they are. A PDF put in the job's folder by hand is moved too. No file is
  written over.

### Web scraping: failed downloads, tried again or not (January 2027)
- **“Retry the failed downloads”**, in the Options beside “Download at most”. On, as before: the papers missed earlier are
  tried again, first. Off: they are left alone, and only the new papers are downloaded. The box holds for the download under
  way, and is kept for the next times.

### The windows keep their settings (December 2026)
- **Every window opens on the settings of the last time:** boxes, numbers, lists and folders of Local extraction, Web
  scraping (its job file and its Options too), Classification, Ranking, ML datasets (its steps, chosen again), Evaluate…,
  the Verify tab, Tracking and the smaller windows, and the “Keep the computer awake” switch. Each change is written at
  once, in `~/.moukhlijmatextract/windows/`, outside the results. An option of the command line (`--workers`, `--out` …)
  holds for that opening only. Not kept: the words typed to find something in a list, the boxes of “Delete outputs…”,
  and API keys, which have their own file.
- **A results folder chosen by hand in Web scraping** is said in the line of the options; its field emptied, each job
  has its own folder again.
- **“Evaluate…” stands next to “4 · Extract”** in the Web scraping window; it was in the Options.

### Copies and damaged PDFs are deleted (December 2026)
- **Copies.** “Delete the extracted PDFs…” kept a PDF that is the same file as another paper's (a preprint and its
  article), though the paper is in the database. It now deletes every PDF whose content the database has read, under
  whatever name, and the next download does not get the copies again.
- **Damaged PDFs.** One the web part downloaded is moved to the Trash by itself, at the end of the extraction or at the
  start of the next download, which looks for a good copy. A damaged PDF of your own is only deleted when you ask.
- **PDFs cut short.** A download checks every page of a PDF, not only the first three: a file cut short (the Wayback
  Machine keeps the first 5 MB of some) is refused, and the next source is asked.

### One package, `mme` (December 2026)
- The code is one Python package, in the folder `mme/`: `mme.extraction` (it was LocalExtraction), `mme.web`
  (WebScraping), `mme.classification` (Classification), `mme.ranking` (SelectingTopMaterial), `mme.evaluation`
  (Evaluation), `mme.datasets` (MLDataset), `mme.app` (mme_gui) and `mme.home` (mme_home). Names such as “Evaluation”
  were too general for a package other programs import.
- The commands (`mme`, `mme-local`, `mme-web` …), the `make` targets and the folders of `~/MoukhlijMatExtract` keep their
  names: nothing of a user's data moves.
- After this update: run `pip install -e .` once in the project folder (`make` does it by itself), and `make app` for the
  Mac app. A script of yours that imported `LocalExtraction` imports `mme.extraction`.

### The result of each step, in a window (December 2026)
- When a step ends — Fetch DOIs, search, download, extraction, re-screen, “Test again”, classification, the Materials
  Project check, ranking, ML datasets, the evaluation, the AI opinion — a window opens with its result: the numbers, the
  main findings, the buttons for what comes next. Finished, stopped or failed, it says so.
- Steps that follow one another share the window, a tab each: a download followed by its extraction shows both. The next
  step does not wait for it to be closed.
- The list of the papers not downloaded opens from the result of the download (“Papers not downloaded…”), no longer by
  itself.
- An extraction that failed is said to have failed; it was said to have found nothing new.
- “⏱ Progress details” gives the result in short once the step ends — the numbers, the first findings, or why it failed.
  It said only “Done”, and how long it took.
- The result of a search says how many new articles it found, how many were accepted and refused, and why: off the topic,
  no free copy known, retracted, already in the list. A stopped search says the same; its count could be lost (0 found).
- The result of a download says why articles were not downloaded and, once stopped, how many were not tried yet. Any other
  step stopped or failed says how far it went.
- An extraction stopped before its first article no longer says that every PDF is in the database.

### macOS, Windows and Ubuntu (December 2026)
- “Good to know”, the window shown at the start, asks for the API keys first, on every system: each website, ✓ once its
  key is there, and the button to enter them.
- “Good to know”, in the main window: what to be careful of on Windows, Ubuntu or macOS before a long step, and what is
  missing on this computer (Tesseract, free space …). Shown at the start until told not to, and by its button.
- Windows: the text is asked to be sharp on screens scaled above 100 %.
- `mme-gui --install-app` adds the program, with its icon, to the Start menu and the Desktop of Windows and to the
  applications of Ubuntu, as it did on macOS.
- Windows: a result file open in Excel is waited for, and a database is saved whole or not at all; the computer stays
  awake for the whole run; no black console window flashes; the Downloads folder is found where Windows puts it.
- Ubuntu: the windows are as wide as the text needs, no button is cut; the information sign is drawn; the Downloads folder
  is found in any language.
- Windows and Ubuntu: the titles of the columns are no longer cut, and a file with no program to open it says so
  instead of an error.
- Every system: `mme-web gui` opens the window again (it stopped with an error).
- The tests of the windows run on Ubuntu too; they were skipped there.

### Wiley's limit, and machine learning in every job (December 2026)
- Wiley allows 60 requests in 10 minutes. The program keeps to it across all its windows and commands, no longer in
  each on its own: one request every 10.5 seconds. A Wiley paper whose turn has not come is looked for at the other
  sources first, so the rest of the list is not held up.
- When Wiley answers “too many requests”, it is asked again after 10 minutes; it was left out for the rest of the run.
- The 19 job files with no keyword on machine learning have eight each (prediction, interatomic potentials, screening).

### Evaluation: battery articles only (December 2026)
- “Make the Excel file” draws only from the scientific articles about batteries of a job's database: articles, preprints,
  reviews and conference papers, by their title and abstract, never by the values extracted. `mme-eval sheet
  --any-subject` draws from every paper. The About sheet says how many papers were not drawn.

### Evaluation: every paper can be drawn (December 2026)
- “Make the Excel file” (Evaluate…, `mme-eval sheet`) draws from every paper with a recorded legal copy, no longer only
  from those whose PDF is still on the computer: a deleted PDF is downloaded again, from the legal sources of the job,
  into `<workbook>_pdfs/`. The Papers sheet says whether it is the same file (`pdf_is`).
- A paper that cannot be downloaded again is replaced by the next one at random and listed in the Not found sheet.
- The window shows how far the downloads are, and a Stop button ends them; what was downloaded is kept.
  `mme-eval sheet --no-download` draws as before.
- `mme-web pdfs` looks for eight papers at the same time.

### Reading of tables (December 2026)
- A salt of a polymer electrolyte whose last digit a table cut off (“LiClO 4” read as LiClO) is no longer taken for a
  solid electrolyte.
- The pre-factor of an Arrhenius law (“σ 0 (S/cm)”, “pre-exponential factor”) is no longer read as an ionic
  conductivity: it has the unit of one, but it is the limit at infinite temperature.
- A table whose header is printed on several lines (“Bulk” above “σ RT” above “(S cm−1)”) is read. The table itself is
  stored as it is printed. A table already read is read as before.

### Papers behind a result (December 2026)
- `mme-web pdfs <values.csv of a ranking> --top 20` puts the PDFs of the best materials in one folder: copied, or downloaded
  again from the legal sources when they were deleted, with a report of what was not found.

### Speed and documents (December 2026)
- The answers of the local model are added to their file one by one; the whole file was written again for each.
- The pages of a PDF that cannot hold a table (nothing drawn on them, no “Table” in their text) are no longer read for
  one, and a page leaves the memory once read. The tables found are the same.
- The guides no longer give an old number of search sources.

### Evaluation (December 2026)
- `mme-eval reference --against <database>` also says how many entries of OBELiX and Liverpool were found in their very
  papers, when the database has them.
- The random draw and the 95 % intervals use the seed of the written protocol, 20261114, when none is given (it was 7). A
  workbook made before keeps its own seed. The intervals of a score made again can move a little; the scores do not.

### Safety of the keys and of the files (December 2026)
- No API key is written in a log, a report or an error message: the text of a failed request held its whole address.
- The tables, the checks made by hand and the annotation workbook are on the disk before they take the place of the old
  ones: a power cut leaves the old file or the new one, never an empty one.

### Values read and ranked (December 2026)
These change what an extraction reads and what a ranking gives.
- When OpenAlex does not know a paper, or cannot be reached, its DOI is the one its file is named after, or one printed on
  the first page: it could be that of a paper it cites. Reading a database again corrects those it has.
- An ionic conductivity the paper states at 100 °C or more is flagged above 10 S/cm, no longer above 0.1 S/cm: 0.2 S/cm at
  300 °C is a normal value of Na3Zr2Si2PO12. `docs/LIMITATIONS.md` says what each limit rests on.
- `python -m mme.extraction.reread <database>` reads the stored sentences again with today's rules, without the PDFs, into
  a copy with a report and the list of changes; `--accept` puts the copy in the database's place, with its `data_dictionary.csv`.
- “4,2 × 10−4 S/cm” and “0,34 eV”, with a decimal comma, are read.
- An article counts once: a second file of an article the database has (the same DOI and title: the German and the
  international edition of Angewandte Chemie) is recorded in `papers.csv` with `same_paper_as`, and gives no values.
- A power of ten whose number was not read is no value: “7.25 ∙10−4 S/cm” and “(4.25 ± 0.15) × 10−5 S/cm” are read whole
  (they were 10−4 and 10−5), and the “× 10−4” of a column title is left out.
- The error in brackets after a number is passed over: “3.1(2) × 10−4 S/cm” is 3.1 × 10−4 (it was read as 10−4), and
  “0.34(5) eV” is read. “10−9.7 cm2/s” is a power of ten (it was read as 7 and 10 cm2/s). nS/cm, named ionic or electronic
  resistivities in Ω cm, and diffusion coefficients in mm2/s, µm2/s, nm2/ns or Å2/ps are read too.
- “10−12 mS/cm” is the power of ten it is, no longer the range 10 to 12. “10–14 mS/cm”, with a dash, stays a range, and
  `needs_check` names the values where the two cannot be told apart.
- A “±” or a “×” that the PDF lost is put back: “0.34  0.05 eV” is 0.34 ± 0.05 eV (the error was read as the value) and
  “2.210-5 S/cm” is 2.2 × 10−5 S/cm.
- A value whose mobile ion neither the paper nor the formula names is of no ion (`mobile_ion` NONE), where it was taken
  for Li+. The values an earlier version called Li+ for that reason are left out of the Li+ rankings and datasets too.
- No extraction starts without the spaCy model `en_core_web_sm`, and no other model is used: the same PDF gives the same
  values on every computer.
- The lines of a table are found about 19 times faster, with the same result.
- **The ranking is strict by default:** only materials that hold the mobile ion, with 3 values or more from 2 papers or
  more, of one kind of energy (`arrhenius`) or, for a conductivity, at a temperature the paper states. `--all-values`, or
  *Strict* unticked in the window, ranks every value in range as before.
- The value that stands for a material is the plain median of its values: the extraction's confidence, which does not
  tell right values from wrong ones, weighs nothing any more.
- A material that rests on one value has no rank interval (“one value”), where it had a narrow, certain-looking one.
- The checks by hand of the conductivities and of the diffusion coefficients count in the ranking and in the ML datasets,
  where “checked by hand only” let every one of them through.
- The Arrhenius cross-check is about 5 times faster, with the same result.
- **A physics check:** the conductivity, the diffusion coefficient and the activation energy a paper gives of one
  material are set against each other, by the Nernst–Einstein relation and by the prefactor they imply. A value that none
  agrees with is flagged (Verify tab, `physics_check` in `values.csv`, `python -m mme.extraction.physics`).
- The Arrhenius cross-check says which line it used, ln(σT) or ln(σ), with its R² and whether the slope changes along it.
  Conductivities that lie on no line no longer judge a value.
- **A diffusion coefficient says which one it is:** the new column `diffusion_kind` tells tracer, self, jump and chemical
  diffusion apart, and a prefactor D0 is flagged. Older databases get the column from their own sentences.
- The salts of liquid, gel and polymer electrolytes (LiPF6, LiTFSI, NaClO4, Zn(CF3SO3)2, …) are flagged and left out of
  the rankings: the conductivity given with one is that of its solution. “Ta:LLZO” is read as a doped sample.
- More energies that are not of an ion's migration are told apart and kept out of the rankings: the steps of a catalysed
  reaction (water splitting, CO2 or N2 reduction), adatoms of a growing film, polarons, traps and dopant ionization, the
  SEI and the charge-transfer resistance.
- A doped sample whose composition the paper does not write (“Ga-doped Li7La3Zr2O12”) is a material of its own in the
  classification, the ML datasets and the duplicate check, as it was in the ranking. It took the class and the key of
  its parent, and so gave its values to it; it keeps the class.
- **`temperature` and `pressure` hold only what the paper states.** The default taken when it states none is in two new
  columns, `assumed_temperature` and `assumed_pressure`. A database of an earlier version is brought up to date from its
  `basis` column, without reading a PDF. The windows and the exports write “(assumed)” after a default, and the ML
  datasets have `temperature_basis`.

### Evaluation and documents (December 2026)
- `mme-eval score` also gives precision, recall and F1 field by field; `mme-eval agree`, Cohen's kappa field by field.
- The documents say what the program does: bootstrap intervals only, no calibration scores, the current commands,
  setup steps and download sources, the measured precision, and an evaluation protocol that can be followed.
- Development status: Beta.

### Added

- **A log that reads at a glance:** in the Activity tab and at the bottom of the Web scraping and Local extraction
  windows, each line is the time, a coloured sign (▶ step, ✓ done, ! warning, ✕ problem), a few plain words, then the
  details in grey. Lines that repeat are joined: the pages of a PDF read as images, the papers saved so far, the
  sources of one keyword, the PDFs skipped. Each paper read takes one line. “Copy the log” copies the full messages.
- **One job file per electrode material:** 12 for cathodes (`cathode_lco`, `cathode_nmc_nca`, `cathode_olivine`,
  `cathode_sulfur`, …) and 11 for anodes (`anode_graphite`, `anode_silicon`, `anode_lithium_metal`, …), beside those of
  the electrolyte families. `docs/FAMILIES.md` lists them.
- **The job files are in three folders:** `configs/electrolyte/`, `configs/cathode/` and `configs/anode/`, in
  `~/MoukhlijMatExtract` as in the source (`resources/configs/`). The list of the Web scraping window shows the three.
  The job files an earlier version put in `configs/` move into their folder at the next start, with your changes; a
  job file of your own stays where it is. A path without the folder (`--job configs/halide.yaml`) still works.
- **“After 1 · Fetch DOIs, search the articles”**, a box of the Web scraping window: the fetch goes on by itself into
  2 · Search. Ticked or unticked during the fetch, it holds; a fetch stopped or failed goes no further.
- **Fetch DOIs asks every search source of the job**, not only OpenAlex, Crossref, Semantic Scholar and arXiv:
  Europe PMC, OpenAIRE, DOAJ, J-STAGE, Scopus, NASA ADS, Zenodo, DataCite and the others of `search.sources`, through
  the clients 2 · Search uses. A source whose key is not set is left out, with a line saying so. One keyword of the
  test run gave 887 new DOIs instead of 242.
- **Three new search sources:** `osti` (OSTI.GOV, the US Department of Energy's index: articles, many as the public
  accepted manuscript, and national-laboratory reports), `hal` (HAL, the French national open archive) and `cinii`
  (CiNii Research, Japan; an optional free application ID, `CINII_APPID`). New jobs search them; an existing job file
  uses them once they are added to its `search.sources`.
- **A job file that searches every source gets the ones added later**, as it already did for the download sources; one
  that left some out keeps its choice, and a new source you untick stays off (`search.sources_known`).
- **“Test again…”** (the Candidates tab) and `mme-web run --retry` put back in line the papers that failed, were closed or
  were rejected, with new tries. The second copy of a paper that could not be had (its preprint, say) is tried in its
  place, after it, and never both.
- **Eight university repositories are searched**, for their theses and the articles their researchers deposited:
  Maryland and Virginia Tech (United States), Cambridge (United Kingdom), Toronto and Calgary (Canada), Aalto (Finland),
  NTU (Singapore) and UNSW (Australia). Their files are downloaded from the repository itself. Free, no key.
- **A university's thesis no longer takes the DOI of an article it is made of**, which had it filed as that article.
- **Four national services are searched:** `swepub` (the Swedish universities), `nva` (Norway), `mpgpure` (the Max Planck
  Society, Germany) and `trdizin` (the journals of Türkiye). The files Norway and the Max Planck Society make public are
  downloaded. Free, no key.
- **ISTEX is searched** (`istex`): the French national archive of the publishers' journals, some thirty million articles,
  in their full text. It finds papers whose abstract does not name what they measured. Free, no key; its files, kept for
  the members of French institutions, are not downloaded from it.
- **More of Germany is searched:** `dnb` (the German National Library: theses and open-access articles, with its own copy of
  each file, those of universities whose sites forbid programs included), the universities of Giessen, Ulm, Stuttgart and
  Hannover, the TU and the Humboldt University in Berlin, and the Fraunhofer Society. The DOI kept is the journal's, not
  the one a repository gave its copy. Free, no key.
- **Seventeen more sources around the world:** MIT (through its libraries' service for programs), Minnesota, Washington,
  Wisconsin, Colorado State and Delaware (United States), Edinburgh (United Kingdom), Waterloo, Alberta, McMaster, Ottawa
  and Queen's (Canada), the National Research Council of Italy, the Ural Federal University (Russia), IISER Pune
  (India), Kyoto (Japan) and Brno (Czechia). Mostly theses. Files are downloaded from all but MIT and Italy, whose sites
  turn programs away. Free, no key.
- **More of Japan and Korea is searched:** `nims` (Japan's National Institute for Materials Science, with its files), `kci`
  (the Korea Citation Index) and `koreascience` (the journals of Korea's scientific societies, many of whose DOIs the
  large indexes miss). KCI holds no file and KoreaScience keeps programs from its PDFs. Free, no key.
- **More of China and India is searched:** `jim` and `materreports` (the Journal of Inorganic Materials and Materials
  Reports, whose Chinese DOIs the large indexes often miss), `polyu` (Hong Kong), `ntutaiwan` and `nycu` (Taiwan), `iitg` and
  `thapar` (the theses of IIT Guwahati and the Thapar Institute). Files are downloaded from all but Thapar, whose
  robots.txt forbids it, and National Taiwan University, which holds few. Free, no key.
- **OpenAlex's own PDFs are a download source** (`openalexpdf`): OpenAlex keeps the PDF of some 70 million open-access
  papers, also those of publishers whose sites refuse programs (Wiley, ACS, RSC, …). A free key gives about 100 a day;
  credit bought on top is never spent. A paper it holds once the day's files are used up is shown as “OpenAlex has it
  (daily limit)” and is got by a later download. The papers given up on earlier that it holds are tried again.
- **The API keys are checked each time they are about to be used** (`mme-web`, `mme-dois`, the Web scraping window, and
  the key of Materials Project in the Classification window): one small request
  per key that is set, all at once, about two seconds. A key its service refuses — expired, revoked, mistyped, or a
  subscription that ended — is said with where a new one is had. In the two windows, the
  **API keys…** button carries a red badge with the number of keys refused; clicked, it opens the keys, each card saying
  what its service answered.
  A key saved from any window is checked again by itself.
  A service that does not answer is "not checked", never a bad key. Elsevier's key is checked with its institutional
  token when one is set, as the program uses it. `MME_SKIP_KEY_CHECK=1` turns the check off.
- **4,274 more queries in the job files** (5,396 before): for every family of electrolytes, cathodes and anodes, single
  compositions taken from recent papers and reviews, and recent subjects (oxyhalides, high-entropy materials,
  Wadsley-Roth anodes, interphases, machine-learned potentials). The topic words gained the new formulas. A job file
  already in `~/MoukhlijMatExtract/configs` is yours and is not changed.
- **More queries for the garnet and NASICON jobs:** machine learning and prediction (75 and 62 queries).

### Changed

- **The Web scraping window is simpler:** the job file, the four steps, Stop, Pause and the progress are in view; the
  rest opens with the dark red button **Options “Must see” ▾** — which steps follow one another, “Download at most”, the articles filter, the results
  folder, Webscraping settings…, Check setup, Get the rest with my browser…, Evaluate…, Delete outputs…. Folded away,
  every option holds, and a line says which are on. The steps of a search and the progress bar show while they are of
  use. The list of papers has about twice the room. Each time the window opens, after “Before you start”, a small
  window in the middle points to the Options and says what they hold.
  “Don't show this message again” turns that window off; a box of the Options brings it back. Neither has the
  “Keep the computer awake” switch: that of the main window is right behind them.
  On a small screen (1024 × 768), the options opened take most of the window, so there is little to scroll.
- **A window started from a terminal runs under the name MME**, not “python3.13”, from its first moment: in the Dock,
  the app switcher, the menu bar and the title of the terminal's tab (macOS, Linux). MoukhlijMatExtract.app keeps its
  name.
- **“Check setup” is a window to read at a glance:** whether the setup is ready, how many services work, need a look or
  wait for a key, then each of them under “The essentials”, “Finding the papers” and “Downloading the papers”, shown
  the moment it answers. A key that is not set is no longer shown as a fault: its line has a button to where it is had.
  “Check again”, “Copy the report”, and a box to show only what does not work. `mme-web --check` prints each line as it
  comes.
- **The “Activation energies” tab is gone** from the Local extraction and Web scraping windows: it repeated the Verify
  tab, which shows the same values beside their pages. One line above the tabs says what the results folder holds, with
  the “Results” menu (every table, the folder, the workbook, the rebuild). A finished extraction opens the Verify tab.
- **“☕ Keep the computer awake” is in one place:** at the bottom of every window, the main window and the dialogs
  included, and nowhere else.
- **The website is a button, “Project Website ↗”**, after the words “See the documentation online:”, at the bottom of
  every window, in place of its long address.
- **All the help is behind one button, “☰ Manual”.** Its window has three tabs: how to use the program and what it
  needs; the flow of the project; every command with its options. The Requirements and Make commands buttons are gone
  from the main window.
- **The flow shows the commands.** Each step of the Process flow (the “⇄ Flow” button of every window, and the Manual)
  names its command; clicked, it gives every command of the step, with a link that copies it: those of the program
  installed with pip (`pip install …`, `mme gui`, `mme local`, `mme web --stage fetch`, …), from any
  folder, then the `make` ones of the source code.
- **Work already done is not repeated.** Fetch DOIs no longer looks up, at every run, the details of the DOIs that
  OpenAlex and Crossref had already answered for (a look-up that got no answer is still tried again); the search no
  longer asks for the abstracts of papers already downloaded.
- **Fetch DOIs no longer waits for its slowest source.** Each source has its own line of keywords: a keyword waits 15 s
  at most for a source once another has answered, and a slower one catches up on its own while the search goes on. A
  source that refused goes on with its line after its rest; after three refusals in a row its searches are left to the
  watcher for an hour. A long list is no longer saved after every keyword, but often enough to lose only seconds.
- **Fetch DOIs says what it waits for.** Its keywords all asked, the window stayed on the last one while the slower
  sites ended their searches, as if it were stuck. It now says which sites it waits for, how many searches each has
  left and the time left.
- **Fetch DOIs ends sooner.** Once the last keyword is asked, the slower sources only end their searches of the job's
  own keywords; the added ones (topic and property words) they had not reached, or had refused, are left for the next
  run, instead of holding this one for days.
- **Fetch DOIs started again goes on from where it was.** The window counts the searches (keyword × source), those of
  the earlier runs too: stopped at 63 %, it shows 63 % again, not keyword 1. The keywords every source has answered are
  passed over at once.
- **The slow sites no longer hold up a search started again.** The keywords only they have still to answer wait in their
  own line, and the added keywords the most sites have still to answer come first: the fast sites get their new searches
  at once. While a keyword waits, the window says which sites are being asked.
- **Fetch DOIs asks a source that refuses its key only once.** It asked it again at every keyword, each time refused.
  It now says so once, with the service's own words (“You cannot consume this service”: the subscription of the key is
  not approved yet), and goes on without it; the next run asks it again.
- **Fetch DOIs reports the searches it missed.** At the end, the log and the result card say how many, by which sites and
  why (key refused, slow or busy site, error); “Show the missed searches” opens their list, one line per site and
  keyword (`dois.missed.csv`, beside the DOI list). The next run asks them again.
- **Zenodo gives only papers on the subject.** It matches any one word of a keyword (“migration” brought papers on
  people moving abroad): the papers without most of the words are left out, and the search ends where the subject does.
- **The words of a measurement alone no longer make a paper on the subject** (Crossref, Zenodo): for “Li3LuCl6
  activation energy”, a page on activation energy in general is left out. A formula written with subscripts is found.
- **OpenAIRE answers again:** its address had changed, and every search and abstract look-up there failed.
- **Fetch DOIs asks its sources at the same time.** OpenAlex, Crossref, Semantic Scholar and arXiv are asked together
  for each keyword, so a keyword takes as long as its slowest source instead of the four added up (two keywords: 15 s
  instead of 24 s). Pause and Stop reach every source; the answers are added in the same order as before.
- **A source whose limit is used up rests until it resets.** When a source says it takes no more requests for longer
  than a minute (OpenAlex's daily budget), Fetch DOIs stops asking it until then, instead of waiting through five
  retries — almost four minutes — at every keyword. Its searches are left to the watcher and to the next run.
- **A source that refuses or does not answer sits out ten minutes.** Once its own retries are spent, Fetch DOIs leaves
  its searches of the next ten minutes to the watcher, so that one source down does not hold up every keyword.
- **“Created by” is no longer at the bottom of every window**: the author is named in About.
- **The program wears its own logo.** The drawings of `brand/` are the icon of the windows and of the Mac app, the
  mark at the top of every window, and the logo of the README.
- **The small “please wait” window is larger and says more:** the program's name and mark, the name of the step under
  way (on several lines when it is long), and how long it has lasted.

### Fixed

- **1 · Fetch DOIs follows the settings saved while it runs.** It read the job file once, at its start: a keyword, a
  source or years changed meanwhile waited for the next run, though the window said they were followed. Now a keyword or
  source added is asked, one taken away is not, one put back is asked all it missed, and other years ask again.
- **“Download the papers the screening rejected”, turned on during a download, holds for that download:** the rejected
  papers join it, after those already in line, instead of waiting for the next one.
- **The same setting turned off leaves those papers again,** also those in line in the download under way. They stayed
  approved, and the next downloads still took them. A yes set by hand stays.
- **An API key saved while a step runs is used by that step.** The download kept the keys it had started with, and a
  Wiley or Elsevier key added meanwhile could even be missed by the next one. Now the next paper is asked with it; a
  search source left out for want of its key, or that had refused the old one, is asked all it missed.
- **A filter turned off tries again all it had left out.** Papers were screened once: after a change to the relevance
  score, the articles filter, the words, the minimum score or “Also keep papers no free copy is known for”, those left
  out stayed out until “Re-screen with the settings…”. The next search or download now decides them again by itself, and
  a download under way does it at once. A yes or no set by hand stays.
- **Papers given up on are tried again once something new could get them:** a download source ticked, a key set (Wiley's
  token brings back the Wiley papers), Elsevier's institutional token, or a larger “largest PDF”. A download under way
  tries again at its end those it had just missed, and those that were under way when it changed.
- **The count of a download ends full when papers leave it** (a setting turned off): it could end at “4 of 5”.
- **Years, preprints or the results per source changed during a search hold for the keywords already asked:** they are
  asked again with them, in that search. A keyword or a source added while the abstracts are looked up is asked too.
- **A link to PubMed Central gives its PDF.** The links an index gave to an article's page there were followed as they
  were, and the site answers programs with a page: the file is now taken from the copy PubMed Central keeps for them.
- **`mme-dois` uses the keys of the API keys window.** Run as a command, Fetch DOIs read only the `.env` file an
  earlier version kept beside the package, so a key replaced in the window (CORE's, in the case found) was still sent
  in its old, refused form. It now reads `~/MoukhlijMatExtract/.env` first, like every other part.
- **PDFs that are copies of a paper of the database are no longer counted as left to extract.** The count went by the
  file's name only, so a paper saved twice under two names was announced as “to extract” before every run, though the
  run read none of them again. A copy counts once, until a run has recognised it.
- **“Extraction failed” is no longer said when nothing was left to extract.** A run whose only unread PDFs are damaged
  or incomplete now says “Nothing new to extract”, names them, and says what to do. Any failure names its PDFs.
- **Closing a window or quitting during a run no longer loses the last batch.** A part window closed (or “‹ Back”)
  while its step ran disappeared at once while the step went on saving with no window; quitting the main window (its
  close button or ⌘Q) then ended the program with the save half done, and the papers of the last batch were lost
  (the database itself stayed whole). Now the step is stopped, its “Stopping — saving the work” banner shown, and the
  window closes once the save is done; the main window's close button and ⌘Q stop every running step and wait for
  them, as a first Ctrl-C does. Closed again while it saves, it asks whether to quit at once (the app has no
  terminal for a second Ctrl-C).
- **A save or a record that fails stops the run at once.** When saving a batch failed in the middle of an extraction
  (a full disk, a table that cannot be read), or filing a downloaded paper failed, every PDF still queued was read or
  downloaded, one after the other, before the error was said: hours on a large folder, and none of it saved. The
  queued PDFs are now dropped at once and the error said.
- **A long extraction no longer fills the computer's memory and freezes the window.** With a large database (28,000
  papers, a `database.json` of 1 GB) the program took 10 GB and more on a computer of 8 GB: the window froze for
  minutes at a time, the computer slowed down, and the run took hours longer. Three causes:
  - *Each save read the whole database.* Every 50 PDFs, `database.json` and every table were read into memory, merged
    with the new papers and written again: about 120 kB for each paper of the database, so 3.5 GB at 28,000 papers.
    A save now goes through each file a paper or a row at a time, writes the new file beside the old one, and replaces
    the old files once every one is written. It holds 150 to 180 MB however large the database (measured from 1,000 to
    10,000 papers of the garnet/NASICON database; before: 550 MB at 3,000). The files are the same, byte for byte; a
    table or a `database.json` in another order or layout (edited by hand) is merged as before.
  - *Every paper of a run stayed in memory until the run ended* (0.1 MB each: 1 GB for 9,400 PDFs), kept by the
    extraction and by the window for its last summary. A paper is let go once it is saved; the summary counts them.
  - *The workbook was built whole in memory* at the end of a run. It is written a sheet and a row at a time: the same
    cells, 200 MB instead of 470 MB for 3,000 papers.

### Changed

- **A doped sample is no longer ranked as its undoped parent.** "Ga-doped Li7La3Zr2O12", whose amount the paper does not
  give, carries the parent's composition, and its values counted as the parent's. It is now an entry of its own, marked
  "dopant amount not stated", and `--element Ga` finds it. A series without its x is marked "composition not stated (a
  series)". `--stated-composition-only` (a box in the window) leaves both out. Rankings change: make them again.
- **The amount written before a dopant is read** ("12.5% Zr-doped LiTaSiO5", "20 mol% Y-doped BaZrO3"): samples of
  2 % and of 4 % are two materials. A share by weight is no amount of the dopant. Papers already extracted keep their
  names until they are extracted again.
- **The classification writes one folder, `by_property/`.** `crystal_structure/` and `structure_families/`, which stood
  beside it with the complete tables, are merged into it: each family has them in `all_values/`
  (`by_property/crystal_structure/garnet/all_values/`), beside its clean tables by property. The two old folders are
  removed by the next classification, once the new one is written whole.
  - The folders per ion and component of the complete tables (`garnet/Li/bulk/`) are no longer written: they repeated
    the same values. Filter `all_values/` on `mobile_ion` and `transport_component`; the clean values keep their
    folders per ion, type and origin. `activation_energy_by_component.csv` has no `folder` column any more.
  - ML datasets reads the new folder, and the old ones until the classification is run again; the names of the
    families, and so the saved settings, do not change.
  - To rank one class: `mme-rank --source Classification/by_property/crystal_structure/garnet/all_values`.

### Added

- **An AI second opinion on the values, in the Verify tab (optional, off).** A model that runs on this computer (Ollama)
  rereads the sentence of a value and says whether it agrees: "agrees", "disagrees" or "can't tell", beside the value.
  "AI opinion…" shows five models, Qwen3.5 2B, 4B, 9B and 27B and Gemma 4 31B, with what this computer has the memory
  for, and counts how often the model chosen was right on the values checked by hand. It changes no value, check or
  ranking; nothing is sent out, installed or downloaded without being asked. The answers are kept in `AI opinions/`,
  with the model, its version and the question.
- **The top candidates first, in the Verify tab.** “Values: behind the top candidates” lists the activation energies the
  best-ranked materials rest on, in the order of the ranking: the first 10, 20, 50 or 100 of one ion and transport
  component, or of all. “Rank again” ranks with the checks made since. Nothing is written: the ranking is made in the
  tab, by the settings of the last one saved of the database, else by the defaults.
- **Open-access papers are read from their publisher's XML.** “3 · Download” saves it beside the PDF, from Europe PMC, and
  the extraction reads the text from it: powers of ten, citations and tables are stated there, not guessed from the
  page. The PDF still gives the page of each value; the XML alone is enough when the PDF is gone. A paper read from its
  PDF before is read again once, unless values of it were checked by hand. `extracted_with` in `papers.csv` says which
  papers were read this way. Two settings in “Webscraping settings…”: `fetch.xml` (on) and `fetch.xml_database` (off:
  also the papers of the database whose PDF was deleted).
- **One material compared across the papers, in the Verify tab.** Each value is set against what the other papers report
  for the same thing: the same composition (and dopant), ion, component, origin, kind of energy, and phase when both
  state it; conductivities near room temperature, on a log scale. A value far from at least three other papers is shown
  in purple and comes early in the list, its details say by how much, and "Values: far from other papers" lists them
  all, the furthest first. "Compare papers…" shows one material's values side by side, on a scale and in a table; "Check
  it" goes to the value and its page. A paper counts once and a cited value is no evidence; far does not mean wrong, and
  nothing is changed or left out because of it.
- **Activation energies read from Arrhenius plots: "Digitize a plot…" in the Verify tab.** Many papers give their
  activation energy only as the slope of a plot, which the extraction does not read. The window lists the figures whose
  caption tells of such a plot in the papers without an activation energy, and shows the page: click two ticks of each
  axis, then the points of one sample; the line is fitted as you click (Ea, its error, R²). Axes in 1000/T, 10000/T,
  1/T, K or °C, against the log10, the ln or powers of ten of σT or σ. The values are kept in
  `Verification/<database>.digitized.csv`, with their points, outside the database: a rebuild never loses them. They
  count as checked by hand, and the ranking reads them where the paper prints no value for that material. The ML
  datasets do not read them yet.
- **The extraction window shows what its results folder already holds when it opens.** A card counts the articles,
  the activation energies, those to look at and those checked by hand, with the same buttons as after a run:
  "Check the values (Verify)" opens the Verify tab with the values of the PDFs already extracted, with no run first.
  The button reads the values again when the tab is already open. After a run, the card of that run takes its place;
  an emptied folder shows none.
- **The extraction windows open without freezing.** The Activation energies tab (local and web windows) reads its
  table in the background, and the card of what the folder holds follows once it is read. On a database of 30,000
  articles the window answered at once, its longest pause 0.8 s (the list being filled), where it froze for about 8 s.
- **The Verify tab reads its values without holding the window.** The reading runs in the background, under the
  "Working …" wheel. On a database of 30,000 articles the window paused at most 0.3 s, where it froze for about 8 s
  before. A verdict key pressed while the list is being read again does nothing; Refresh waits for the reading.
- **The Verify tab says what its colours mean.** A legend above the list: not checked yet, disputed by the Arrhenius
  check (orange, activation energies only), correct (green), wrong (red), "!" flagged by the extraction, shaded rows
  only guiding the eye. In a very short window it gives way, so the list keeps its room.
- **`configs/garnet_nasicon.yaml`: machine learning, AI and prediction.** 127 more queries (659 in all) and 13 more
  full-text searches (17), in the words the articles use (neural network, interatomic potential, Bayesian optimization,
  high-throughput screening …). The full-text ones also find the general papers whose title names neither family. A job
  file already in the main folder is not changed.
- **A small “Working …” window with a turning wheel** whenever a click keeps the program busy for more than 0.4 s, in
  every window: it names the button pressed and, after 3 s, says for how long. It is drawn by a small process of its own
  (`gui/busy_window.py`), so it turns even while the window is frozen; it takes no focus and has no icon in the Dock. It
  is not shown for a question or a dialog that waits for an answer, nor while another program is in front.
- **The “Working …” window also shows after Stop**, saying “Stopping — saving the work”, until the step has saved
  what it finished and ended: in the extraction and the web steps, from the Progress window, and after Ctrl-C in the
  terminal (shown then over the program's window though the terminal is in front).
- **Verify tab: conductivities and diffusion coefficients**, checked like the activation energies, each property in a file
  of its own. The ranking and the ML datasets still read the checks of the activation energies only.
  - The temperature and the mobile ion can be corrected (`450 °C` is written as the database does, `723.1 K`).
  - Which values to check: every one, the clean set, or the materials with both an activation energy and an ionic
    conductivity in one paper; of every crystal family or of one.
  - A check follows its value when a new extraction reads it with another temperature, label or material.
  - The article opens by its DOI when its PDF is no longer in the folder.
  - Fixed: a component corrected to a grain boundary is written `grain_boundary`, as in the database.
- **Classification: perovskites that were left without a crystal family.** An oxide ABO3 of large A cations is now
  recognised by its composition when no paper states its structure: the series Li3xLa2/3-xTiO3 (LLTO, read only at
  x = 0.25, where it has more A cations than sites), the titanates and niobates of a partly empty A site (La0.56TiO3,
  Na0.25La0.25NbO3), and doped titanates, zirconates, hafnates and stannates of Ca, Sr, Ba, K and Na. The sites must be filled as in a
  perovskite and the charges balance, so columbites, tungsten bronzes and layered titanates stay out; what the papers
  state still comes first, then a structure measured in Materials Project or COD.
- **ML datasets: all the transport ions in one dataset.** `mme-ml-export --ion all`, or “all ions in one dataset” under
  *Mobile ion* in the window, writes one dataset with every conducting ion (`…_all_ions`) instead of one per ion, which
  stays the default. It is the per-ion datasets put together: a material with values of two ions has a row for each, and
  a measurement is never merged with one of another ion. Its datasheet counts each ion.
  - `dataset.csv` has a `mobile_ion` column, in every dataset.
  - In the window, the dataset name follows the settings until another is typed: it kept the name of the first ones.
- **ML datasets of electronic conductivity are no longer empty.** Every value was left out as carried by no conducting
  ion. The choice of an ion does not apply to this property now: it has one dataset (`garnet_sigma_e`), its
  `mobile_ion` column saying `electron`; `--ion Li+` is refused for it.
- **Classification by property: the electronic conductivities have their tables.** They were in no branch, for the same
  reason. They are now under `electron` in the place of the ion
  (`by_property/…/electronic_conductivity/electron/total/experimental/`).
- **Every setting holds for the step under way.** A setting changed while a step runs is no longer kept for the next
  run: the step follows it.
  - *Long steps follow it as they go.* 2 · Web scraping reads its job file again at each checkpoint of a search, a
    download or an extraction (at most once a second): saved by “Search settings…” or “Webscraping settings…” (both
    open during a step now), by hand or by another program, what changed holds from there on. A keyword or a source
    taken away is not asked any more, one added is asked by the same search; snowballing or a full-text search turned
    off stops; the selection criterion, the articles filter, the rejected and closed papers hold for the screening that
    ends the search; the sources of copies, the largest PDF, the downloads at once and “Download at most” hold for the
    next papers of the download; the wished properties hold for the next PDFs extracted. `mme-web` follows its job file
    the same way. “After 2 · Search, download the papers proposed” and “then extract them” are read when the search or
    the download ends. “PDFs read at once” holds for the next PDFs of an extraction under way (1 · Local and 2 · Web).
    What was finished before the change stays as it was; a PDF being read or downloaded ends as it began. Two settings
    wait for the next step: the folder of the PDFs, and the domain during an extraction (one database holds one domain);
    the log says so.
  - *Short steps are made again.* An option of 4 · Ranking (the criteria file included), the databases or the folder of
    3 · Classification, or the folder, the seed, the number of papers or the re-scoring of the evaluation, changed while
    that step runs: once it ends it is made again with the settings as they are, so what the window shows and writes
    follows them.
- **Web scraping: download the papers the screening rejected.** A new box in “Webscraping settings…”, “Download the
  papers the screening rejected” (`screen.approve_rejected` in the job file). On, every paper the screening left out
  and not downloaded yet is approved for download at the end of every search and when “3 · Download” starts, including
  those rejected by earlier searches, and the download takes them. A no set by hand, duplicates, retracted papers and
  (without `propose_closed`) papers with no known free copy stay out. The window says how many papers that approves,
  and shows them while they download: in “2 · Search does”, the pipeline line, the first line and the progress of
  “3 · Download”, their state in the Candidates tab and its new filter “Rejected, kept for download”.
- **The ranking and the ML datasets take the families of the classification.** The extraction knows the crystal family
  of some materials only; 3 · Classification gives every material one. It now writes `material_links.csv`: each material
  of each database (database, paper, material id) with its crystal family, chemical family and nature. 4 · Ranking
  shows each material's crystal family (a `crystal family` column in the window; `crystal_family` and `chemical_family`
  in its files) and can rank one family only ("Crystal family" in the window, `mme-rank --family garnet`). 5 · ML
  datasets fills `crystal_structure` and `structure_family` of a whole database's values from it, and the datasheet
  says where the families come from. Both say when there is no classification yet, or when a database was extracted
  again after it. A new classification makes a new ranking: the ranking's fingerprint holds its time.
- **Classification: an "API keys…" window for the structure databases.** The keys of Materials Project, MPDS and ICSD
  are typed in the Classification window (and in its Materials Project check window), in the same `.env` as the keys
  of 2 · Web scraping, whose other keys are kept.
- **Classification: the crystal families of solid electrolytes, cathodes and anodes.** New families: LGPS-type (no
  longer only a type named after a compound), Na3PS4-type, Li3MX6-type (Li3YCl6, Li3InCl6, Li2ZrCl6, trigonal or
  monoclinic), beta-alumina, Li3N-type, pyrochlore, apatite, melilite, brownmillerite, Ruddlesden-Popper, tysonite;
  Prussian blue analogue, alluaudite, hollandite, Chevrel, pyrite; rutile, anatase, Wadsley-Roth, corundum, diamond.
  Each is named from what the papers call it ("β″-alumina", "K2NiF4-type", "Li3InCl6-type", "Prussian white" …),
  settled by the compositions that leave no doubt (doped CeO2, stabilised ZrO2 and δ-Bi2O3 are fluorite; TiNb2O7 is
  Wadsley-Roth; La2Zr2O7 a pyrochlore, but not La2Ti2O7), and matched to reference structures in the Materials
  Project check (Li2MnO3, MoS2, TiS2 added to layered; Na4Zr2(SiO4)3 to NASICON). `FAMILY_USES` says what each is a
  material of. The extraction reads the new structure words, and a cathode or anode database flags the new
  electrolyte families as solid electrolytes. (`Classification/classify.py`, `LocalExtraction/chemistry.py`,
  `LocalExtraction/context.py`, `LocalExtraction/scope.py`)
- **Classification: a series by its end members.** The Materials Project check looks up a series of one variable
  (Li3+xGexP1-xO4) by its end members (Li3PO4 at x = 0, Li4GeO4 at x = 1) and gives it their family when both are of
  the same one; one whose ends differ (Ba1-xLaxF2+x: fluorite and tysonite) says so.
- **Classification: charge-balanced parents.** A dopant of another charge is set in its parent compound charge-balanced
  as well: Ce0.8Gd0.2O1.9 is measured on CeO2 (fluorite), not on the reduced Ce11O20.
- **Extraction: more names of battery materials.** LYC, LYB, LZC, LSPS, LSiPS, LTP, LZP, NZP, LVP, NVPF, TNO, GDC,
  CGO, SDC, YSZ, LSGM, and NCM beside NMC.

- **Classification: more structure databases, licensed ones with your licence.** After Materials Project, the check
  now asks, in this order: **your own CIF files** in `Classification/structures/` (one folder per database:
  `ICSD/`, `SpringerMaterials/`, `Pearson/` …; the way in for SpringerMaterials, which has no programming
  interface, and for CIF files exported from ICSD Web or Pearson's Crystal Data); **ICSD** through its API, with an
  ICSD licence and its API agreement (`ICSD_LOGIN`, `ICSD_PASSWORD`); **MPDS** — the Pauling File, the data of
  Pearson's Crystal Data — with the key of a subscription (`MPDS_API_KEY`); then **COD** through OPTIMADE. A database
  without its key, licence or files is not asked, and the window says what it needs; the two new cards are in the
  API keys window. Sites shared by several elements are read as the element that fills most of each.
  (`Classification/sources.py`)
- **Classification: the structure type named.** Each structure found gets the name of its structure type: the
  database's own (MPDS prototype, ICSD structure type, a CIF file's), else — for a structure of none of the families —
  the AFLOW prototype it matches, offline (pymatgen's library: Corundum, Ilmenite, CsCl-type B2 …). The name never
  gives a family. New columns: `structure_type` in materials_project.csv, `mp_structure_type` in all_materials.csv.
- **Classification: the nature of each material.** New columns `nature` and `nature_basis`: crystalline (a crystal
  family, a crystal system or space group its papers state, or a measured structure found in a database), amorphous
  or glass and glass-ceramic (as its papers state), a metal or alloy, a hybrid organic-inorganic or molecular
  compound, a solid-solution series (Li3+xGexP1-xO4), a mixture of compounds (Li4SiO4-Li3PO4, 30Li2O-20TiO2-…), or not
  known — each with how it is known.
- **Classification: the crystal family of doped compositions and of the materials the papers leave without one,
  from observed structures.** The Materials Project check now also looks up the parent compound of a doped or
  non-stoichiometric composition: each dopant is set aside to the main element of its site, and the nearest observed
  compound of the elements left gives its family (Li6.4La3Zr1.4Ta0.6O12 → Li7La3Zr2O12, a garnet;
  Li1.3Al0.3Ti1.7(PO4)3 → LiTi2(PO4)3, NASICON). What Materials Project leaves without a family is then looked up in
  COD, the Crystallography Open Database, through OPTIMADE (`Classification/optimade.py`; a database that does not
  answer is skipped and said in the log). A material its papers and its composition give no family is classified with
  the family found, which goes into the class folders and so to the ranking of a class and the ML export; its basis
  says where it came from, and a doped variant of it takes it as it takes any family of its analogues. A family the
  papers give is never replaced. After a check that found such families, the window (and `mme-classify
  --materials-project`) classifies again by itself. New columns of materials_project.csv: `parent`, `source`.
- **mme-gui: a banner in the terminal while the window is open.** What runs, since when, the main folder, that
  closing the terminal closes the program and that Ctrl-C closes the window; a last line when the window is closed,
  with how long it was open.
- **🔎 Materials Project check, in Classification: a window first.** The button opens a small window that shows the
  checks done before in the classification folder: when the last one ran, how many materials it checked, how each
  stands beside the family the papers give (said again for the families of the current classification), and which
  materials were classified since and are not asked yet. A table lists the materials checked, those whose family
  differs first; a double click opens a material's page in Materials Project. The check starts from the window's
  button, with its progress in the window, and the window shows what it found when it is done. A classification that
  runs meanwhile keeps the button greyed out until it is done.
- **🕘 Tracking…, in Local extraction and Web scraping: everything tracked, by time.** A live window (read again by
  itself while a step runs) with the tabs Timeline (every download and every PDF read, newest first), Downloads (web:
  where each paper stands now), Extractions (what came of each PDF) and Runs (each download and extraction, when and
  how long). A card per result with its count filters the lines; search, period, export of the view; double-click or
  right-click to open the PDF, show it in its folder, open the paper's page. New record: `extraction_log.csv`, one
  line per PDF read, every run kept.
- **📋 Summary…, in Local extraction and Web scraping: how many papers stand where.** Beside 🕘 Tracking…, a window with
  one section per stage of the part, each count with its share and what to do. Local extraction: the extraction —
  extracted, no data, damaged files, failed, copies, not read yet. Web scraping: the downloads — downloaded, damaged
  files, to download by hand (the site refuses programs, a subscription is needed, or no open copy), missed (tried
  again by the next download), waiting, still to download — then the extraction. Both parts end with the values in the
  database: activation energy, ionic conductivity, electronic conductivity and diffusion coefficient, each with its
  number of papers and materials, its median and how many values need a check. Counted from the records the Tracking
  window reads, so both agree; it follows a running step and copies as text.
- **📋 Summary…, in Classification: the share of each family, as rings.** One ring for the crystal families (NASICON,
  garnet, argyrodite …), one for the structure families (oxide, sulfide, halide …), each family a slice in its own
  colour with its percentage. Beside the ring, each family's materials, share, papers and lowest activation energy.
  The eight largest families get a colour each; the smaller ones are summed up as *Other families*, and the materials
  of no known crystal family are a grey slice of their own. The same two rings are among the charts of
  📊 Statistics… (a new chart kind, `donut`), saved with the others as 300 dpi PNG and SVG.
- **The class folders split by mobile ion: `garnet/Li/`, `garnet/Na/`, …** Each class folder keeps every value of
  the class; inside it, one folder per mobile ion is the database of the class's values of that ion alone (its
  materials with their values of that ion, the tables of values, properties and papers), and the sub-classes by
  transport component move inside it: `garnet/Li/bulk/`, `garnet/Li/total/` in place of `garnet/bulk/`, which mixed
  the ions. `activation_energy_by_component.csv` has one line per class, ion and component (a `mobile_ion` column),
  `summary.csv` a `mobile_ions` column (materials per ion), and the terminal shows the ions under each class.
- **Each mobile ion apart: Li+ conductors with Li+ conductors, Na+ with Na+, …** — in the ranking, the classification
  and the ML datasets, as the transport components already were. The ion of a value is its `mobile_ion`, in one
  spelling (Li+, Na+, K+, Ag+, Cu+, Mg2+, Zn2+, Ca2+, Al3+, Cs+, Rb+, H+, O2-, F-); a value no conducting ion carries
  (electrons, Co) is in none of them.
  - **Ranking:** one ranking per ion and component, written to `results/<ion>/<component>/` (`results/Li/total/`,
    `results/Na/total/`, …; `summary.csv` gains a `mobile_ion` column). A material with values of two ions is in the
    ranking of each, with that ion's values only. `--ion Li+` (`make rank ION=Li+`) ranks one ion only; the window
    chooses the ion its tabs show. `results/bulk/` and the others of earlier versions, which ranked every ion
    together, are taken away at the next ranking.
  - **Classification:** the classification by property gains the level of the ion: family ▸ property ▸ mobile ion ▸
    type ▸ origin (`by_property/…/<property>/Li/bulk/experimental/`, and a `mobile_ion` column in `tree.csv`). Every
    material says its mobile ions (`mobile_ions` in `materials.csv`, `all_materials.csv` and the window).
  - **ML datasets:** one dataset per ion by default (`…_Li`, `…_Na`), each with only its own ion's values left out
    in `excluded.csv` (the datasheet counts the others). `--ion Na+` makes one; a settings file of earlier versions
    (`"mobile_ion": "any"`) makes one per ion too.
- **The ranking by ionic conductivity, beside the ranking by activation energy.** `mme-rank --rank-by
  ionic-conductivity`, or **Rank by** in the Ranking window; activation energy stays the default.
  - **Classes:** those of the new `criteria_conductivity.toml`: Superionic σ ≥ 1×10⁻³ S/cm, Performant ≥ 1×10⁻⁴,
    Acceptable ≥ 1×10⁻⁵, the highest first.
  - **Room temperature only (20–30 °C):** a value at 573 K takes no part, and the line of each folder counts those
    left out. A conductivity quoted without a temperature is taken to be at room temperature and marked
    `room temperature assumed`; `--stated-temperature-only` (a box in the window) leaves those out.
  - **On a log scale:** the median of a material's conductivities, the borderline margin (0.1 decade), the rank
    intervals and the report's axis.
  - **Its own files:** `SelectingTopMaterial/results_ionic_conductivity/`, with the columns `ionic_conductivity_S_cm`,
    `sigma_min_S_cm`, `sigma_max_S_cm`; the statistics charts read it too, and “Delete outputs…” offers it.
  - **Of activation energies only:** `--kind` and `--verified-only` are refused for it; in the window they are greyed
    out.
- **Two more legal sources of PDFs: preprint servers and the Wayback Machine.**
  - **`preprint`:** the preprint of a journal article on the server its authors posted it to (Research Square, OSF,
    Authorea, TechRxiv, EGUsphere, …), found through Crossref, which links a preprint to its article
    ("is-preprint-of"); the newest version first, under the server's robots.txt. ChemRxiv (a bot check for
    programs), SSRN (its terms forbid automated downloads) and Preprints.org (it refuses programs) are left out.
    Asked after every source of the published article: a preprint is the version before peer review.
  - **`wayback`:** the Internet Archive's copy of the open-access PDF of a paper under a Creative Commons licence,
    when its own link no longer gives it. Found in the Wayback Machine's index (captures that were a file and
    answered 200); a PDF archived gzip-compressed is unpacked. Asked last.
  - **Your job files:** a job that used every fetch source gets the two new ones; one that left sources out does
    not. Job files now record the sources they knew (`fetch.sources_known`), so a new source you untick stays off.
  - **Open-access journals read from their own page** also include, by DOI, Communications Materials,
    Communications Chemistry and the Royal Society of Chemistry's Chemical Science, Materials Advances, Nanoscale
    Advances and EES Batteries, for every year to 2029. RSC Advances and Energy Advances articles of 2026 were left
    out (their DOIs start with d6).
- **🔎 Materials Project check, in Classification: the family of each material's observed structure.** In the
  window (beside 📋 Summary…) or `mme-classify --materials-project`. Each material of a plain, whole-number formula
  is looked up in Materials Project; only its entries matched to an experimental (ICSD) structure count, a computed
  structure alone being no evidence. That structure is compared with the reference structures of the families
  (LLZO for garnet, LiZr2(PO4)3 for NASICON, Li6PS5Cl for argyrodite …, pinned by formula and space group) by
  pymatgen's StructureMatcher, on the arrangement of the sites: the mobile cations, the framework cations by their
  coordination, the anions. Polymorphs within 0.03 eV/atom of the most stable one that are of another family make it
  *ambiguous*. Written to `materials_project.csv` and in five columns beside `crystal_structure` in
  `all_materials.csv` (`mp_family`, `mp_check`, `mp_id`, `mp_space_group`, `icsd_ids`), kept by the next
  classification. `crystal_structure` is never changed: `mp_check` says whether Materials Project agrees, differs
  (check it), finds a family the classification did not, or has nothing to say (doped, no observed entry, another
  structure type). Uses the key `MP_API_KEY`; the answers are cached for 180 days. On the web database (4,918
  materials): 121 agree, 44 found by Materials Project only, 4 differ, 6 ambiguous; the doped and non-stoichiometric
  ones (2,709) are not looked up.
- **A paper another job downloaded is copied, not downloaded again.** Before a download, each paper's DOI is looked up
  in the ledgers of the other jobs and in every database of `~/MoukhlijMatExtract` (web jobs and Local extraction). A
  PDF still in another job's folder, with the record of its legal source, is copied with that record (and where it was
  copied from); one another job extracted whose PDF is gone is downloaded for this job, and said. The other jobs'
  ledgers are opened read-only.
- **Delete the extracted PDFs…** After every extraction (its results card) and in the Tracking window: the PDFs whose
  values are in the database go to the Trash to free the disk — only a PDF read in full whose checksum is the one
  papers.csv recorded; damaged, failed and not yet extracted PDFs are kept. A web paper deleted this way is not
  downloaded again.
- **A damaged PDF taken for extracted counts as not extracted.** An error page saved under `.pdf` that entered the
  database as a paper with no data (before such files were caught) is found damaged; its paper goes back to
  downloaded, so that once its PDF is deleted the next download gets it again. The good copy then replaces its row.
- **Where every PDF and every download stands, in a file you can open: `extraction_status.csv` and
  `download_status.csv`.**
  - **Extraction** (`extraction_status.csv`, next to `papers.csv`): one line per PDF — extracted (with the number
    of values), no data, damaged, failed, or a copy of another PDF — with what to do, its path and whether it is still
    in the folder. The damaged ones come first. A web page or another file saved under `.pdf` is now said to be
    damaged (PyMuPDF opened it as a document, and it entered the database as a paper with no data).
  - **Download** (`download_status.csv`, in the papers folder): one line per paper to download — damaged, not
    downloaded (why, and what to do), waiting, PDF deleted, to download, downloaded, extracted — the ones that need
    you first.
  - **A deleted PDF is downloaded again only when it was never extracted.** Delete a damaged PDF and the next
    “3 · Download” gets it again; a paper already extracted is not downloaded again when its PDF is deleted (its
    values are in the database). Before, every downloaded paper was skipped, its PDF there or not.

- **“📊 Statistics…” in every window that has statistics**: a window of charts about the work done, read from that
  window's own files (never changed), each chart's finding in its title (“1 in 229 papers found yields an activation
  energy”), the numbers on the bars, light or dark like the windows. **Refresh** reads the files again (a running
  search grows); the charts are read on a working thread, so the window never waits.
  - **2 · Web scraping:** the corpus funnel (found → proposed → downloaded → extracted → with an activation energy),
    where each paper is now, papers found per search source, papers by year, the ten publishers (proposed and
    downloaded), why downloads failed, legal copies per source, searches finished per day; then the database's charts.
  - **1 · Local extraction** (and the database of a web job): values per property, activation energies by transport
    component, measured or computed and own or cited, their distribution against the electrolyte classes, the kind of
    energy, the mobile ion, why values are flagged, the distribution of ionic conductivities, papers by year.
  - **3 · Ranking:** for each component, materials per class, the 15 best materials, the evidence each rank rests on.
    **4 · Classification:** materials per crystal-structure type and per structure family, the median activation
    energy of each family. **5 · ML datasets** (after a dataset is made): the target's distribution, values per
    material, why values were left out. **Evaluation…:** precision, recall and F1 per property, and the benchmark.
  - **Save the charts (PNG 300 dpi + SVG):** every chart into `~/MoukhlijMatExtract/Statistics/PNG/` (300 dpi) and
    `~/MoukhlijMatExtract/Statistics/SVG/`, named `<window>-<job>_<chart>_<date>_<time>` so nothing is overwritten;
    always light, for print. **Open the Statistics folder** opens it.
  - matplotlib is now a declared dependency (it was installed with pymatgen).
- **Full-text search on OpenAlex: the papers that report the data, even when their abstract does not say so.**
  - **What:** a job's `search.fulltext_queries` (one per line, its phrases in quotes, e.g.
    `"activation energy" "ionic conductivity"`) finds every work whose full text holds each phrase exactly, from
    OpenAlex's index of the full texts it can read, up to `search.fulltext_max` (100,000) each, 200 to a request.
    `search.fulltext_open_only` keeps the works with a known free copy only. Needs the free `OPENALEX_API_KEY` for
    more than the first page.
  - **The screening:** the phrases count as the property words found (in the full text, worth as much as in a
    title); the topic words must still be in the title or abstract. A paper turned down before only because its
    abstract lacked the property words is scored again (not one a person turned down).
  - **How much:** "activation energy" with "ionic conductivity" is in the full text of 21,951 works;
    "activation energy" "garnet" "ionic conductivity" proposed 714 papers in a test, 229 of them turned down by
    the abstract screening of the garnet/NASICON job.
  - **Every shipped job file** has its full-text searches (domain jobs: three to five; family jobs: the family's
    names with "activation energy" or "Arrhenius" and "ionic conductivity"). Job files already in
    `~/MoukhlijMatExtract/configs` are yours and kept: add the lines in **Search settings… → Full-text searches**.
  - **The window:** a box in Search settings (tab 1), and a phase of its own in the progress of 2 · Search.
- **arXiv's bulk copy:** an arXiv PDF is first taken from arXiv's public bulk copy on Google Cloud (the one the arXiv
  dataset on Kaggle points to, kept current), the newest version, with no pause between two files; arxiv.org (15 s
  between PDFs, as its robots.txt asks) is tried when a paper is not there yet. Old identifiers
  (`cond-mat/0101001`) too.
- **`mme-web update --all`** (`make update ALL=1`): every job file, the ones never run included (searched in full),
  one after the other — the whole literature of every family and domain in one command; with `--yes` nothing waits
  for a review.
- **A doped sample named after its parent is its own material.** "Ta-LLZO", "Ga–LLZO", "Al,Ga-LLZO", "Ta-doped
  LLZO", "Ga and Al co-doped LLZO", "Al-substituted Li7La3Zr2O12" are read as "Ta-doped Li7La3Zr2O12" (and so on),
  with the parent's composition, in the value's own sentence. Before, such a value fell back on the paragraph's
  parent compound (wrong material), or was flagged and left out of the ranking. In the two web databases, 52 of 915
  and 61 of 1,041 activation energies go to their doped sample (68 of them had been left out). A single capital is
  taken for a dopant only with the word ("S-doped LLZO"; "S-LLZO" is a tag). The worked example's cited
  conductivity of "Fe-stabilized LLZO" is now `Fe-doped Li7La3Zr2O12`.
- **`paper/paper.md` and `paper/paper.bib`**: the article for the Journal of Open Source Software (883 words), every
  reference checked against Crossref and DataCite.

- **How long a step will take, said when it starts, and “⏱ Progress details”** in every window that runs a long
  step (Web scraping: Fetch DOIs, Search, Download, Extract, Re-screen; Local extraction; Classification; Ranking).
  - **The estimate:** a step starts with *“Fetch DOIs — 532 searches · estimated about 26 min (from your earlier
    runs) · done around 15:12”*. It comes from the pace each phase had on this computer in the runs finished before
    (seconds per search, per paper, per PDF, kept in `~/.moukhlijmatextract/timings.json` as a running mean). Before
    a phase has run once, a first guess is used and said to be one. The Fetch DOIs question shows the estimate before
    anything starts.
  - **The line of the step in dark yellow** while it runs (readable in light and dark mode), back to its colour at
    the end. It ends with *“about 6 min left · done around 15:12”*.
  - **“⏱ Progress details”**, beside the line, opens a window that follows the step live: started, elapsed, time
    left, expected end, pace and state; the overall progress; each phase ticked off (✓ done, ▶ now, ○ next) with its
    count, its bar, its time and its time left; what it searches or fetches now, and the counters (new DOIs, new
    papers …); a chart of the pace (items per minute); the timeline of what was searched or fetched, and when; Pause /
    Resume and Stop; “Save the timeline (CSV)…”. It stays after the step ends, to look back at the last run, and
    follows the next step when one starts.
  - **Long times read as a person says them:** 45 s · 26 min · 1 h 20 min · 14 h · 2 days 3 h · 9 days — many
    minutes in hours, many hours in days (the progress lines, the estimates, the details window, and the time a step
    took on its card).
  - **“✓ If you stop now, … is saved”**, under the line while a step runs (and in the details window), said for each
    step as it is: every DOI found so far (Fetch DOIs); the papers found so far, and the next search goes on from
    there (Search); every PDF downloaded so far (Download); every PDF already extracted, and the next extraction
    reads only the rest (Extract, Local extraction). Not said for the steps that cannot be stopped half-way: the
    classification and the ranking (they write everything at once, in seconds), the re-screen (it finishes by itself).

- **One copy of each window.** A window asked for while it is already open is not opened a second time: the open
  one comes to the front (shown again if it was minimised), and a message says *“… is already open. Only one can be
  open at a time — it has been brought to the front.”* Different windows still open side by side (rank while a web
  search runs).
  - **Which:** the five parts; Results… and Delete outputs… of each part; Requirements, Manual, Make commands, About
    & methods; the Process flow and the Classification flow; Evaluate…, API keys…, Search settings…, the browser
    helper and “Browse the CSV files…”.
  - Asked from another window, the Process flow that is already open moves its “You are here” to that window.
  - The check is in each window's own opening (`LocalExtraction/gui/single.py`), so every way to it is covered: a
    button of the main window, of a part, or a link.

- **A floating “⇄ Flow” button in every window**: it opens the **Process flow**, the whole program from scratch,
  window by window.
  - **The flow:** start (install, Requirements, the main folder, the main window). Then build the database: your own
    PDFs, or the web (choose a job → 1 · Fetch DOIs → 2 · Search → review the candidates → 3 · Download → 4 ·
    Extract). Then use it (check values by hand, ③ Ranking, ④ Classification → ⑤ ML datasets), measure the accuracy
    (Evaluate… → you annotate → the scores → benchmark and gold standard) and share it (release → Zenodo; make paper
    → the article). Each step names its window and button.
  - **“You are here”** marks the steps of the window it was opened from (all six web steps from Web scraping).
  - **A click on a step** says where to click, what it does and why it matters; the steps of the five parts have an
    “Open …” button.
  - **The button** sits where it covers no button, field, scroll bar or link, looked for again when the window is
    resized. A drag moves it, and then it stays where it was put.

- **“Add MoukhlijMatExtract to the Dock?”** (macOS): when the main window opens and the program is not in the Dock,
  a small window offers to put it there, so it starts with one click.
  - **Add to the Dock** makes `~/Applications/MoukhlijMatExtract.app` if it is missing, adds it to the end of the
    Dock (once) and restarts the Dock so it shows at once.
  - **Not now** asks again next time; **Don't ask again** is remembered. `mme-gui --install-app` / `make app` still
    make the app, to drag to the Dock by hand.
  - It waits until any other question of the main window has been answered, and is never shown on Windows or Linux.

- **Real progress in every window that runs a long step**: a filled progress bar and a line that says what it is
  doing, how many of how many, and the time left once a few items set the pace.
  - **Web scraping, “2 · Search”**: in place of “Searching with 2,540 saved DOIs and 532 saved keywords …”, each phase
    in turn. The keywords show the source and keyword asked now and the new papers so far (*Searching the keywords —
    148 of 2,128 searches · OpenAlex: “LLZO garnet” · 312 new papers so far · about 6 min left*). Then come the
    OpenAlex records of the new papers, the missing abstracts (with how many were found), snowballing and the
    scoring.
  - **Web scraping, “1 · Fetch DOIs”**: the bar fills with the keyword searches (it only moved to and fro). **Re-screen**:
    the papers scored, of how many.
  - **Download and extraction** (web and local): *Downloading — 12 of 40 papers · about 3 min left*; *Extracting — 7 of
    25 PDFs · <file> · about 2 min left*.
  - **Classification, “▶ Classify everything”**: a bar and its four steps (reading the databases, classifying, writing
    one database per class, the classification by property family by family).
  - **Ranking**: a bar beside “Rank” and its steps; the Materials Project entries, composition by composition.
  - The progress never stops a step: a display that fails is ignored.

### Changed

- **The website moved** to
  [younesmoukhlij.github.io/MoukhlijMatExtractWebSite](https://younesmoukhlij.github.io/MoukhlijMatExtractWebSite).
  The windows, the README and `pyproject.toml` point to it.

- **The order of the parts: 3 · Classification, 4 · Ranking, 5 · ML datasets.** The classification comes before the
  ranking and the ML datasets, since both take its families. The main window, the process diagram, the guide, the
  manual, `make help` and the labels of every window follow the new order.

- **Web scraping: "After 2 · Search, download the papers proposed" is greyed out while a step runs.** The box is read
  once, when 2 · Search starts, so ticking it during a search changed nothing. It now cannot be changed until the step
  ends: tick it before pressing 2 · Search.
- **A short README, for someone who installs MME with pip.** What it does, how to install it, the five steps (window
  and terminal), setting up the web search, one example value, where the files go, where to get help, and the
  citation and licence. Every link is a full address; the links to `docs/`, which
  is no longer in the repository, are gone.

- **The repository in six folders** (from seventeen at its root):
  - `core/`: the pipeline (LocalExtraction, WebScraping, SelectingTopMaterial, Classification, Evaluation);
  - `export/`: MLDataset and Release;
  - `app/`: mme_gui and mme_home;
  - `resources/`: `configs/` (the job files) and `examples/` (the worked example);
  - `docs/`, with the article drafts in `docs/paper/`;
  - `scripts/`.

  The package names, the commands, the installed wheel and the folders of `~/MoukhlijMatExtract` are unchanged.
  From a checkout, run `make install` (or `pip install -e .`) once after updating; a part started from its folder
  is now `python core/LocalExtraction`.
- **README rewritten as an overview for users and reviewers**: the project in one minute, why it exists, one real
  extracted value with its provenance, the pipeline and the extraction engine as diagrams, the 25 search and 17
  copy sources, the ranking, classification and ML datasets, the measured accuracy with its limits, reproducibility,
  the program's windows, install, quick start, the folders, the repository layout, platforms and tests, and an index
  of the documents. The step-by-step guide and every option stay in `docs/MANUAL.md` and `docs/COMMANDS.md`. Links
  to the documents are absolute.

- **The author's terms, under the AGPL (`NOTICE`).** The code stays under the GNU AGPL-3.0-or-later, with the
  additional terms its section 7 permits: every copy keeps the author's name, the copyright notice and
  `CITATION.cff` (7(b)); a modified version is marked as modified, with who changed it and when, and is never
  presented as the original or as endorsed by the author (7(c)); the names MoukhlijMatExtract and MME are not
  granted to modified versions (7(e)). `CONTRIBUTING.md` now says that the official version accepts no outside
  changes (bug reports and suggestions stay welcome), and `.github/CODEOWNERS` makes the author the reviewer of
  every change. `NOTICE` ships with the package.

### Removed

- **The release command (`mme-release`, `make release`) and the Docker image (`Dockerfile`, `make paper-docker`).**
  Neither is needed to extract, rank, classify, export or evaluate, and the pinned `requirements.lock`
  (`make install-locked`) gives the exact environment. The check that only papers with a recorded legal copy are
  drawn for annotation, with its refusal of shadow-library copies, moved to `Evaluation/legal.py`, as did the licence
  test of the gold standard; the run-manifest and data-dictionary tests moved to `LocalExtraction/tests/`.
  The package now installs nine commands.

### Fixed

- **Extraction: NMC111 is a third of each metal.** The digits of NMCxyz were read as tenths (NMC111 →
  LiNi0.1Mn0.1Co0.1O2); they are a ratio.
- **Classification: a Materials Project check stopped half-way keeps what it was told.** The answers of Materials
  Project are now saved to `.materials_project_cache.json.gz` every ten requests while the entries are asked, not
  only at the end, so a check stopped half-way (the window closed) does not ask them again. What a finished check
  writes was already kept: `materials_project.csv` and the cache stay in the classification folder when classifying
  again, and the columns `mp_family`, `mp_check` … come back into `all_materials.csv` (now tested through the window).

- **Web scraping: no crash when the question "Check the skipped articles" cannot be shown.** On macOS, Tk's yes-or-no
  box can fail with an empty `TclError` when attached to the window, right after the relevance score is switched in
  the settings. The question is then asked on its own window; if that fails too, nothing changes (as for a No) and
  the activity log says that “Re-screen with the settings…” checks the articles again.
- **Semantic Scholar is asked at most once a second, by the whole program.** It allows 1 request per second,
  cumulative across all its endpoints. Each client spaced its own requests, but Fetch DOIs asked the next keyword
  at once, its retries were not spaced, and two runs at the same time (two windows, a window and a command, Fetch
  DOIs during a download) each kept their own pace. Every request to it now waits its turn, shared by every process
  through `~/MoukhlijMatExtract/.rate_limits/`: one every 1.1 s at most, retries included.
- **A garnet silicate is no longer taken for a NASICON.** The composition rule took any A3M2(SiO4)3-like formula for
  a NASICON: Ca3Cr2(SiO4)3, Mg3Al2(SiO4)3 (uvarovite, pyrope) were NASICONs. A silicate with three Si, almost no
  alkali, at least 2.5 Ca/Mg/Mn/Fe and five framework cations per formula is now a garnet; Na4Zr2(SiO4)3 is still a
  NASICON.
- **An analogue has the large and small cations of the material it is the analogue of.** Classification step 7
  compared the anions, mobile cations and a framework cation in common, not how many of each: DyGaO3 was a garnet
  like Gd3Ga5O12. The large (rare earths, alkaline earths) and small framework cations per anion now have to agree
  within 15 %. On the web database 117 materials change class; checked against Materials Project, the new class is
  right for 36 of the 40 it can judge, the old one for 2.
- **A paper marked extracted that is no longer in the database counts as not extracted again.** Deleting a job's
  database (or taking papers out of it) left them marked extracted: with their PDF deleted too, they were never
  downloaded again and their values were lost. They are now extracted again while their PDF is there, downloaded
  again once it is gone.
- **The keyword baseline of `mme-eval benchmark` reads electronic conductivities.** It had no rule for them, and its
  conductivity rule took every conductivity as ionic: an electronic conductivity counted as a wrong ionic value, and
  the baseline scored nothing for electronic conductivity. A conductivity is now electronic when the nearest of the
  words “electronic” / “electron” and “ionic” / “ion” before the value (else the first of them in the sentence) is
  “electronic” or “electron”, and ionic otherwise.

- **A search started again showed 15 % where it had stopped at 78 %.** Nothing was searched twice (every finished
  search is in the ledger and is skipped), but the bar counted the searches source by source, so it began again at 0
  and reached the first source with searches left (one that had refused them) at 15 %.
  - **Now:** the search counts the searches already finished before it starts, and its bar, its line ("8,820 of
    11,704 searches") and its details window start there. Only the searches asked move it.
  - **The time left:** it is measured on the searches this run asks. Skipped searches no longer make it look fast,
    nor shorten the estimates of the next runs.
- **⏱ Progress details disagreed with its window** (the web window's bar at 80 %, the details window at 0 %). The
  window's bar showed the phase under way by count; the details window measured the time spent against the time left,
  near 0 % for a search started again with hours of searches ahead.
  - **Now:** one number for both, in every window (Web scraping, Local extraction, Ranking, Classification): the work
    done over the work known, each phase weighed by its time per item, the items an earlier run finished counted as
    done. Worked out each time the step says how far it is, so the two views read the very same value.
  - **It never goes back:** a phase whose size is known only when it starts adds work, and the bar waits for it to
    catch up. A stopped step stays where it stopped (it read 100 %). The phase rows of the details window still show
    each phase by count.
- **⏱ Progress details stopped adding to its timeline after 2,000 events** (the number it keeps), which a long or
  resumed search reaches in minutes. The newest events now keep arriving at the top; the oldest go after 2,000.
- **Linux, Windows and small screens** (found with the test runs of GitHub on Linux, Windows and macOS, failing since
  18 November, and checked here as a screenless Linux machine and as a 1024 × 768 screen):
  - **Python 3.11** could not load the ML export, the classification by property or the duplicate detection: one
    f-string used quotes that only Python 3.12 allows (`mme-ml-export --list`).
  - **Windows:** the links to the files of this computer were made as `file://C:\…` (not a link a program reads):
    the extraction did not find an archived paper's PDF where papers.csv said it was, and the benchmark's keyword
    baseline found no PDF. They are made as `file:///C:/…` now, and the old ones are still read
    (`LocalExtraction/fileurls.py`).
  - **Windows:** a command whose output went to a file or a pipe stopped on its first ✓, ≥ or → (cp1252 has none of
    them) — even `mme-eval --help > help.txt`. What such a console cannot show is now shown as “?”.
  - **Windows:** the records of what a run wrote (run_manifest.json, the “done” stamps) held `total\values.csv`; they
    hold `total/values.csv` on every system, so a results folder moved to another computer keeps its records.
  - **Windows:** a title of the Process flow ran past its box (the system's font is wider); it is made smaller to
    fit.
  - **Small screens** (1024 × 768, or a laptop at 150 %: 1280 × 720): the tables were crushed by the settings above
    them — the ranking's table got 3 rows, the web window's values to check 1. The ranking's tables keep half of the
    window, the Local / Web / Classification tabs 62 % of a short window, and the settings scroll; the buttons of the
    Verify tab always stay whole.
  - The tests: the main window's ran without a screen and failed (their “skip without a screen” sat on a helper);
    Windows does not hit-test a fully transparent window, so the tests' hidden windows are 2 % opaque there; a test
    no longer deletes a folder whose file is open on Windows, which Windows forbids.
- **Ranking window**: a ranking that failed left the line under the buttons saying “Reading the databases and ranking
  the materials …” after the error message. It now says the ranking failed, and to press Rank to try again.
- **“⇄ Flow” button**: it chose a free corner when a window opened or was resized, but not when another tab was
  shown, so it could sit over a control of that tab (a scroll bar of the Candidates table). A change of tab looks
  for a free spot again (unless the button was dragged).
- **Ranking window**: its settings were cut off on the right at the size it opens at, not only at its smallest. The
  two frames side by side need about 1,270 px and the window opened at 1,260 (smallest 1,000), so the hints, the
  “Verified values only” box and the folder counts ran past the edge. Now the two check boxes are on lines of their
  own, the counts beside each folder are short (all of them are in the “Rule and data” tab), and the window opens
  at 1,320 px (smallest 1,280, or what the screen can show).
- **Web scraping window**: at its smallest size, “Delete outputs…” was squeezed to a sliver (28 of 124 px). A second
  “☕ Keep the computer awake” switch in the row of the steps took its room; the one in the window's footer stays
  (the same switch, for every window).
- **Make commands window**: in dark mode, the badge of the panel had white text on light blue (hard to read); the
  text is now white or near-black, whichever reads better on the colour.

- **“⚙ Make commands” in the main window**: every `make` command explained, and the flow of the whole project.
  - **Project flow**: a diagram from the setup to the end of every branch. You start with *install → test → demo →
    gui*; then your own PDFs (*local*) or papers from the web (*web-check → doi → web*, later *update* and
    *coverage*) build **your database**. From it you rank, classify and make ML datasets. Measuring the accuracy runs
    *eval-sheet → you annotate → eval-score → eval-benchmark*, with *eval-agree*, *eval-gold* and *eval-reference*.
    Sharing runs *release → Zenodo* and *paper → the article*. Each command is a box, its variants (window, cathode,
    anode …) are chips under it, and the upkeep and `*-help` commands have their own box. Click any of them: the
    panel says what it does and why to use it, lists its options, and gives the command to copy.
  - **Every command**: the same explanations as a list by stage, with a search box.
  - A test checks that every target of the Makefile is explained and drawn, so the window keeps up with the Makefile.

- **`mme-eval benchmark`** (`make eval-benchmark`): MoukhlijMatExtract against other methods, on the same annotated
  papers. It scores MoukhlijMatExtract, a **keyword baseline** and any other tool you give it with
  `--tool NAME=file.csv` (ChemDataExtractor, an LLM prompt …). The baseline reads the same PDFs and takes a number
  with the property's unit from a sentence that names the property. Each system gets precision, recall and F1 with
  95 % intervals, per property, plus the paired difference with MoukhlijMatExtract. Output: `benchmark.md`,
  `benchmark.csv`, `benchmark.png`, `baseline_predictions.csv` and the run manifest, in `Evaluation/benchmark/`.
- **`mme-eval gold`** (`make eval-gold`): the annotated papers as a **public gold-standard dataset**, ready for Zenodo.
  `gold.csv` holds every reference value: correct, partly correct (corrected) and missed. With it come `papers.csv`,
  the annotation guide, the agreement of two annotators (`--second`, Cohen's κ), a datasheet (`README.md`),
  `.zenodo.json` (CC BY 4.0) and `SHA256SUMS`. Sentences are quoted only from openly licensed papers.
- **Duplicate detection: one measurement, counted once** (`LocalExtraction/duplicates.py`). A value repeated in its
  paper, or quoted by a later paper, is traced back to its original. Rows match on the same material (by
  composition), property, component, origin and kind of energy, the same value within the evaluation's tolerances,
  and compatible temperatures. Two papers that report the same value as their own are flagged as “possible”, never
  merged.
  - **The ML datasets and the classification by property** count each measurement once: a repeat or a quote goes to
    `excluded.csv` with why. `values.csv` gains `measurement_id`, `duplicate_kind`, `n_papers_reporting` and
    `original_paper`; `dataset.csv` gains `n_measurements`. To keep them all: `--keep-duplicates`
    (`make ml-export KEEP_DUPLICATES=1`) or the new check box of the window.
  - **A report across databases:** `python -m LocalExtraction.duplicates <folder> … --out <folder>`.
- **`make paper`: every table and figure of the article, made again from the data** (`scripts/reproduce_paper.py`).
  It writes the database summary, the duplicates, two figures (activation energies by component, room-temperature
  conductivities), the ranking, the classification and, once papers are annotated, the scores and the benchmark,
  into `~/MoukhlijMatExtract/paper/`. The seeds are fixed. `environment.json` records the commit, Python, every
  package's version, the hash of `requirements.lock` and the inputs' checksums; `RESULTS.md` says what was made and
  what was skipped. A **Dockerfile** pins the same environment (`make paper-docker`).

- **The program's own name on macOS: “MoukhlijMatExtract” in the Dock, the app switcher (⌘-Tab) and the menu bar**,
  in place of “python3.13” (the program runs inside the Python interpreter, which macOS named it after).
  - **`mme-gui --install-app`** (or `make app`) makes `~/Applications/MoukhlijMatExtract.app`, with the program's
    icon. Opened from it, macOS registers the program as that app: the Dock shows its name and icon. The app holds
    no copy of the program: it runs this Python with this environment, so updating the project updates it. Make it
    again after moving the project or its Python.
  - **Started from a terminal** (`mme-gui`), the menu bar says MoukhlijMatExtract too; the Dock, which reads the name
    only as a program starts, keeps the interpreter's name — open the app for the Dock's.

- **Classification by property: “▶ Classify everything” in one click** (and `mme-classify`).
  - **The flow:** ① every family, crystal (garnet, NASICON …) and chemical (oxide, sulfide …) → ② every property
    alone (activation energy, ionic conductivity, diffusion coefficient, electronic conductivity) → ③ every type
    (bulk, grain boundary, total) → ④ every origin (experimental, simulation) → ⑤ the quality defaults of the ML
    datasets → ⑥ one table per branch.
  - **Where:** `Classification/by_property/<axis>/<family>/<property>/<type>/<origin>/` with `dataset.csv` (one row
    per material) and `values.csv` (every value with its sentence and page); `tree.csv` lists every branch with its
    counts, range and best material; `README.md` shows the tree. A branch no value reaches is not written.
  - **The window:** a first tab, **By property**, shows the tree; a branch selected lists its materials, with
    “Open dataset.csv” and “Open its folder”.
  - **“Classification flow…”** opens a window that draws the flow, step by step, with the numbers of the last
    classification (families, values per property, per type, per origin, branches).

- **“‹ Back to the main window” in every window opened from it.**
  - **Where:** at the left of the header band of Local extraction, Web scraping, Ranking, Classification, ML
    datasets and About & methods; at the bottom, in place of “Close”, of the Requirements guide, the Manual, the
    Results and the CSV files. A window opened from another one says “‹ Back”, and goes back to that one.
  - **Polite while a step runs:** in Web scraping and Local extraction it asks first; going back stops the step,
    keeping what it has finished. Classification and Ranking (seconds, their files written in one go: they cannot be
    stopped half-way) ask nothing: “‹ Going back when it's done …”, then back. Opening Classification starts it at
    once, so a Back pressed right away no longer asks to stop it.
  - **Shortcut:** ⌘[ on macOS, Alt+← elsewhere. A window started on its own (`mme-rank gui` …) has none.

- **5 · ML datasets: datasets ready for machine learning** (`mme-ml-export`, a fifth card in the main window).
  - **The window** asks step by step, each step appearing once the one before is answered: ① the family (a crystal
    structure or structure family of 4 · Classification, or a whole database), ② the property (activation energy,
    ionic or electronic conductivity, diffusion coefficient), ③ the transport component, ④ measured or computed,
    ⑤ the filters (result of, kind of energy, temperature, mobile ion, value range, quality, values per material),
    with the count of what is kept updated as they change, then ⑥ **Generate the dataset for ML**.
  - **The folder** `~/MoukhlijMatExtract/Ready for ML/<name>/`: `dataset.csv` (one row per material: median, log10
    for conductivities and diffusion coefficients, spread, number of values and papers, a group column for grouped
    splits), `values.csv` (every value with its sentence and page), `excluded.csv` (every value left out and why),
    `README.md` (a datasheet) and `settings.json` (to make it again).
  - **The checks by hand apply:** a value marked wrong in the Verify tab is left out, a corrected one is taken as
    corrected, and “only the values checked by hand” keeps those alone.
  - **The command:** `mme-ml-export --family garnet --target Ea --component bulk --origin experimental`;
    `--list` shows the families and their values; `make ml-export`, `make ml-gui`.

- **Springer Nature's two keys, and open Springer, Nature and BMC papers downloaded through its Open Access API.**
  - **API keys…:** the Springer Nature card has two inputs, as the Basic plan gives two keys: the **Meta API key**
    (search and abstracts, `SPRINGER_NATURE_API_KEY`, as before) and the **Open Access API key**
    (`SPRINGER_NATURE_OA_KEY`).
  - **A new source of copies, “Springer Nature (open access)” (`springeroa`):** for a Springer, Nature or BMC paper,
    the Open Access API is asked by DOI; it knows the paper only when it is open. The PDF is then downloaded from
    link.springer.com (whose robots.txt allows it), or, for Nature and BMC, from the article page's PDF link. A
    closed paper is not asked again of anyone for this.
  - **Job files:** `springeroa` follows `wiley` in the sources of copies of every shipped job.
  - **Check setup** says whether the Open Access API key works.

- **“☕ Keep the computer awake”** in every window (the footer of each part, and the main window): a long search,
  download or extraction is no longer stopped by the computer going to sleep.
  - **One switch for the program:** ticked in any window, it is ticked in all of them; it stays on until unticked,
    and goes off when the program ends, even after a crash.
  - **How:** macOS `caffeinate` (display, idle and system sleep), Windows' power request, Linux `systemd-inhibit`.
    The switch is greyed out where the computer offers none.
  - **What it cannot do:** keep a laptop awake with its lid closed (macOS's own rule, unless on power with an
    external display).

- **What each download got, and what it missed: the Downloads tab and `download_log.csv`.**
  - **The record:** every download, from the window or the terminal, adds one line per paper to `download_log.csv`
    in the job's papers folder: time, run, result (downloaded, not downloaded, waiting), title, year, journal,
    where the copy came from or why there is none, what to do, the PDF file and the paper's link. Earlier runs are
    kept.
  - **The Downloads tab** (Web scraping window) shows the last download, filled live while it runs, or **every
    paper tried so far** (from the ledger, for the papers downloaded before the log existed). Totals at the top
    (✓ downloaded, ✗ not downloaded, ⏳ waiting), a filter, a search box, and a double-click that opens the PDF or
    the paper's page. “See every paper of this download” on the card at the end of a download opens it.
  - **The Candidates tab** says why a paper was not downloaded in plain words (“not downloaded (2/3 tries) — site
    refuses programs”) instead of the raw error, which stays in the paper's details.
  - **ⓘ lines** at the top of the Candidates and Downloads tabs say what each shows and how to use it.

- **“Get the rest with my browser…”** in the Web scraping window (and “Get them with my browser…” in the window of
  the papers not downloaded): the papers left on the hand list, fetched with your own browser.
  - **Opening:** the pages open in your usual browser, a batch at a time (10 by default), a moment apart.
  - **Taking in:** the PDFs you save arrive in your Downloads folder (or another you choose). Each is moved into
    `by_hand/` once complete and taken in: DOI read from the PDF, title checked, source recorded as “by hand”.
    The hand list is rewritten without it, and the paper's line reads “taken in”.
  - **Nothing else is touched:** only PDFs that arrive after the window opened and name a DOI of the list are moved.
  - **The next batch by itself:** when every paper of a batch is taken in, left in `by_hand/` or skipped (**Skip**),
    the next batch opens on its own (“open the next batch by itself”, ticked by default). 5 papers a batch by default:
    a person's pace, well below what makes a publisher block a network.
  - **Why a person stays in the loop:** the sites left (MDPI, ACS, RSC, SSRN …) refuse programs. Getting past that
    by disguising a program would break their terms and the program's rule of legal sources only.

- **The project's website** ([moukhlijmatextract.vercel.app](https://moukhlijmatextract.vercel.app)): how to use
  the program, step by step, and an overview of the project.
  - **Main window:** when it opens, a card at its top announces the website, with its link. It closes by itself
    after 7 seconds, or at once with its ✕.
  - **Every window:** the website's address is at the bottom, and a click opens it in the browser. It is in the
    footer of the four parts and of the main window, and on a line under each dialog, table of results, guide and
    details window.
  - **Elsewhere:** in About & methods, in the Requirements guide and in the package's links (`pyproject.toml`).
  - **One place to change it:** `LocalExtraction/about.py` (`WEBSITE`).

- **The program's icon.**
  - **Where it shows:** the Dock on macOS, the taskbar on Windows and the title bar on Linux, for every window, in
    place of Tk's blank icon.
  - **What it is:** the crystal of the windows' header on the band's navy. It ships inside the package
    (`LocalExtraction/gui/assets/mme_icon.png`); `scripts/make_icon.py` draws it again.

- **Citation snowballing** (`search.snowball`, `mme-web run --snowball`, "Follow the citations of the papers kept" in
  Search settings…).
  - **Backward:** the papers kept so far give, through OpenAlex, the papers they cite.
  - **Forward:** they also give the papers citing them, the most cited first, up to `search.snowball_citing`.
  - **Screening:** what is new is screened like any other paper and says how it was found (`snowball: cites W…`).
  - **Repeats:** a paper snowballed is not asked again for 30 days.
  - **Window:** the search shows the step as ③ Citations.
- **Coverage of the corpus** (`mme-web coverage`, **Coverage…** in the Web scraping window, `make coverage`).
  - **By job:** papers found, screened, proposed, downloaded (with the share), left without a legal copy, and
    extracted.
  - **By publisher:** the same counts.
  - **Files:** `WebScraping/coverage/coverage.md` and two CSV tables, ready for an article's limitations.
  - **Safety:** the ledgers are only read.
- **Keeping a database current.**
  - **`mme-web run --update`:** searches only from the year of the job's last search.
  - **`mme-web update`:** does the same for every job run before (`make update`).
  - **Scheduling:** the manual shows how to schedule it monthly.
- **A database against the curated ones** (`mme-eval reference --against <results folder>`).
  - **What is compared:** each room-temperature material of OBELiX and of the Liverpool dataset, met in the
    database from any paper. Your median conductivity is set against theirs.
  - **What it gives:** how many of their materials the database holds, and the share agreeing within 0.1, 0.5 and
    1 decade.
  - **First result:** on a copy of the web database, 84 of OBELiX's 464 materials; 63 % within 0.5 decade, 82 %
    within 1 decade.
- **Materials Project entries beside the ranking** (`mme-rank --materials-project`, or in the Ranking window).
  - **Your own key:** typed hidden in the Ranking window's **Materials Project key** field, saved with **Save the
    key**. It also appears in the Web scraping window's API keys.
  - **What it writes:** `materials_project.csv`, with each ranked material's stability, band gap, space group and
    link.
  - **Matching:** by reduced formula.
  - **The ranking itself:** unchanged.
- **Screening that learns from your decisions.**
  - **Training:** after 10 decisions by hand (3 yes and 3 no at least), a model of them gives each paper still
    waiting its chance of a yes (the `model` column, `model_yes` in `candidates.csv`).
  - **Order:** the review list puts the most uncertain first.
  - **Accuracy:** on your own decisions (5-fold), it is written in the log.
  - **Limits:** it decides nothing.
  - **Who decided:** the ledger records which decisions were a person's (`decided_by`).
- **Crash reports.**
  - **Where:** an error the program did not expect is written to `~/MoukhlijMatExtract/logs/crash_<date>.log`, and
    the message says where.
  - **What it holds:** the version, the command, Python, Tk, the system and the traceback.
  - **Coverage:** every command and every window.
- **Every shipped job file checked by the tests.**
  - **Loading:** it loads, with queries and words to screen with.
  - **Folders:** its own folders and DOI list.
  - **Queries:** no query twice.
  - **E-mail:** no personal e-mail.
  - **Version:** the version is checked to be the same in `pyproject.toml` and `CITATION.cff`.

- **Every command in one, and its manual.**
  - **`mme`:** `mme help` lists every command, `mme commands` prints every option of every command, and
    `mme <part> …` runs a part (`mme local`, `mme web run`, `mme rank`, `mme eval score` …). It is installed with
    the package, so a copy without the project folder has every command.
  - **`docs/COMMANDS.md`:** every command with all of its options, written from each command's own `--help`
    (`make commands`).
  - **`docs/MANUAL.md`:** the complete manual for users and reviewers. It covers installing, the three domains,
    every step, the outputs, measuring the accuracy, reproducing a result and the legal sources.
  - **New make options and targets:** `DOMAIN=`, `KIND=`, `ALL_PAPERS=`; `make web-cathode`, `web-anode`,
    `rank-cathode`, `rank-anode`, `local-cathode`, `local-anode`, `commands`, `manual`, `mme-help`.
  - **Tests** check that every option of every command can be given through its make target, and that the
    reference and the manual name only what exists.

- **Three domains: electrolytes, cathodes and anodes.** Each has its own job file, ranking criteria and database.
  - **Job files:** `configs/sse.yaml`, `configs/cathode.yaml`, `configs/anode.yaml`. Each has its own search, download
    folder and DOI list. The cathode and anode starters ship with the package and are made next to `sse.yaml` on the
    first run.
  - **`extract.domain`** in a job file, and `mme-local --domain`: what the database is about, recorded in the run
    manifest. A cathode database keeps cathodes and flags solid electrolytes, interphase salts, alloys and
    lithiated carbon. An anode database keeps alloys, carbons, titanates and conversion oxides, and flags solid
    electrolytes and interphase salts.
  - **`mme-rank --domain cathode | anode`** ranks with `criteria_cathode.toml` / `criteria_anode.toml`: low, moderate
    and high barrier. Their limits are starting points to set for a study.
  - The electrode jobs also extract capacity, capacity retention, voltage and rate capability.

- **`energy_kind`** in the activation-energy table: what kind of energy each "activation energy" is.
  - The kinds: `arrhenius` (the slope of long-range transport: impedance, molecular dynamics, PFG-NMR),
    `migration_barrier` (a static barrier of one hop: NEB), `bvse`, `local_hop` (NMR relaxation, QENS), `vtf`,
    or no ion migration at all (`rotation`, `charge_transfer`, `electron_transfer`), else `unspecified`.
  - It is read from the value's own clause first, then from the method named just before it or the one method
    of the paper. `basis` says which (`kind: stated (NEB)`, `kind: assumed (…)`).
  - Papers give one name to all of these, and they are different quantities: a static barrier leaves out the
    defect formation energy and is lower than the Arrhenius activation energy of the same material
    (`LocalExtraction/energy.py`).
  - `mme-rank --kind arrhenius` ranks one kind only.
  - A database of an earlier version gets the column, from each row's own sentence, when it is brought up to date.
- **Activation energies of something other than ion migration are flagged** (`plausibility: check: …`), so the
  ranking leaves them out by default:
  - anion rotations (marked before, but still ranked);
  - the exchange current or charge transfer at an interface, and ion transfer across one ("through the
    interface", "the PEO|LATP interface", "the SEI and CT processes");
  - electron transfer;
  - reactions ("the nucleation activation energy", "the activation energy of crystallization").
- **Values of materials that are no candidate electrolyte are flagged** (`LocalExtraction/scope.py`); the ranking
  leaves them out by default (`--include-flagged` brings them back):
  - interphase compounds and simple salts (LiF, Li2CO3, CaO …);
  - alloys and lithiated carbon;
  - transition-metal electrode materials (LiCoO2, LiFePO4, Li3V2(PO4)3 …);
  - molecules (H2O);
  - composites with a polymer, a gel or a framework, when the value's own clause says so;
  - doped samples stored under the undoped formula ("the Al-doped LLZO" as Li7La3Zr2O12).
- **Cs+ and Rb+** are recognised as mobile ions.
- `docs/LIMITATIONS.md` § 2 gives a first measurement of the precision of the activation energies on papers that
  were not used to write the rules (37–41 % fully correct, 57–62 % counting doubtful cases), and what limits it.
- **Papers to download by hand.**
  - **The list:** every download lists the papers it could not get in `to_download_by_hand.csv` (papers folder),
    with the link, the reason and what to do.
  - **The window:** a window shows the same list (*Papers not downloaded automatically*), and the result card
    reopens it.
  - **The intake:** a PDF saved from the link into `by_hand/` is taken in by the next download — matched by DOI and
    title — with its source recorded.
- **Sites that refuse programs:** a site that answers HTTP 403 three times in a row is not asked again in the run,
  and its papers lose no try. Redirectors (`doi.org`) are never blocked.
- **`configs/garnet_nasicon.yaml`:** a job for garnet and NASICON solid electrolytes only.
- **`docs/EVALUATION_PROTOCOL.md`:** the held-out evaluation for the garnet/NASICON study, written before the draw.
  `scripts/audit/heldout_source.py` makes the copy of a database without the papers already used.
- **`docs/MANUAL.md` § 12:** the environment variables the commands read.

- **Checking the values by hand — the Verify tab** (windows 1 and 2):
  - **What it shows:** each activation energy beside the page of the PDF it was read from, its sentence marked.
  - **The order:** the values the Arrhenius cross-check disputes first, then those the extraction flagged, then
    the lowest energies.
  - **Verdicts:** correct (c), wrong (w), or corrected (e: material, number, kind, component, origin,
    attribution), with an undo.
  - **Where they are kept:** `~/MoukhlijMatExtract/Verification/<database>.csv` (`LocalExtraction/verification.py`),
    outside the database, so a rebuild never loses them.
  - **In the ranking:** a value marked wrong takes no part, a corrected one takes part as corrected, and
    `--verified-only` (the window's "Verified values only") ranks the checked values alone. The checks are part of
    the ranking's fingerprint.
- **The windows show what a reader needs to judge a value:**
  - **The Activation energies tab:** each value's kind of energy, component, origin, attribution, mobile ion,
    confidence, the extraction's flag ("look at it?", in orange), the hand check and the Arrhenius result. The
    line above counts the values to look at, those checked by hand and those the Arrhenius check disputes.
    Double-clicking a row shows everything about it.
  - **The card of an extraction:** says how many new values need a look, which kinds of energy were found, and
    goes on to the Verify tab.
  - **The main window:** each database's line says how many of its values were checked by hand.
- **The Arrhenius cross-check** (`LocalExtraction/arrhenius.py`):
  - **What it does:** a paper's conductivities at several temperatures give an activation energy (ln σT and ln σ
    fits). It is compared with the value the paper reports.
  - **When it is uncertain:** cited values, room temperature alone, and conductivities that fall with temperature
    are left unchecked.
  - **Where it shows:** "Arrhenius fit disagrees" among a material's checks, `arrhenius_check` beside each value,
    and `python -m LocalExtraction.arrhenius <database>`.
  - **On the current web database:** 11 values checkable, 6 inconsistent — among them a NASICON value read as
    2.4 eV where its paper's conductivities give 0.30 eV.
- **How sure each rank is:**
  - **Rank intervals:** 1,000 resamplings of every material's values (fixed seed; `--bootstrap N`) give
    `rank_95`, the 95 % interval of each rank, and `p_top10`, the share of resamplings that put it in the top 10.
  - **Evidence tier:** A (3 values or more from 2 papers or more), B (2 values or more) or C (a single value).
  - **Where they show:** in every table, the report and the window, and on the card ("5 of the first 10 stay in
    the top 10 in 90 % of the resamplings").

### Fixed

- **Ctrl-C in the terminal froze a window that was running a step.** The window closed at once, but the step (a
  search, a download, an extraction) was never told to stop: its threads went on working with no window, and the
  program never ended. Now Ctrl-C (or SIGTERM, or the terminal closed) presses Stop on every running step, says to
  wait while it saves, keeps the window until the step has ended, says it stopped cleanly, then closes. A second
  Ctrl-C quits at once. With nothing running, the window closes at once, as before.

- **Six bugs found in a review of the newest features.**
  - **ML datasets:** a dataset name typed with `../` could write outside `Ready for ML/` (now kept inside); two
    spellings of one material from a whole database were two materials (now merged by composition, as
    Classification does); changing an earlier step while the count was being updated could crash the window.
  - **Downloads tab:** a line of `download_log.csv` still being written could show as a broken row; the log was read
    again at each key typed in the Candidates filter.
  - **Browser helper:** a new PDF whose browser kept the server's date was ignored, and the PDFs already in a folder
    chosen with “Change…” were taken for new ones. Watching now starts from a snapshot of the folder's names.
  - **Keep awake (Linux):** after a crash or a kill, the sleep lock stayed until the computer restarted; it now ends
    with the program, as on macOS.
  - **Stopping from the terminal:** “Stopped cleanly” was said after “Quitting at once”.
  - **Springer Nature:** its daily quota used up held its papers in the rounds at the end of a download; they are now
    filed and asked again by the next download.

- **A crash, “KeyError: 'popdown'”, when the mouse wheel turned over the open list of a dropdown** (the ML datasets
  window, and any window whose controls scroll). The open list is a window Tk makes itself, with no Python widget
  behind it; the scrolling area now asks by window name, and the wheel scrolls the list.

- **OSTI held hundreds of papers it could never have had.**
  - **The cause:** OSTI (the US Department of Energy's repository) was asked about every paper; it ran into its
    limits, and every later paper was marked “refused by OSTI” and waited for the end of the download.
  - **Now:** OSTI is asked only about papers OpenAlex ties to the US DOE: a DOE funder or one of its offices (Office
    of Science, Basic Energy Sciences, EERE, ARPA-E …), or an author at a DOE national laboratory. A paper OpenAlex
    does not know is still asked, rather than a DOE paper missed. Of 25 papers that waited on OSTI, none was tied to
    the DOE; the three papers OSTI had supplied all are.

- **Stopping from the terminal says what happens.** Every stop signal — Ctrl-C, `kill` (SIGTERM), the terminal
  closed (SIGHUP), Ctrl-Break — shows a box: please wait, the work is being saved and finished; then a box when it
  has stopped cleanly. A second signal quits at once, said too.
  - **Long commands** (`mme-local`, `mme-web`, `mme-eval`, `mme-dois`) stop after the item under way, saving what
    is finished, as Stop does in the window.
  - **Short commands** (`mme-rank`, `mme-classify`, `mme-release`) finish and save first, then stop.

- **A download spent a day retrying papers Semantic Scholar had refused.**
  - **The cause:** after three “too many requests” (HTTP 429), the download stops asking Semantic Scholar for the
    run. Every later paper without a copy was then marked “waiting: refused by Semantic Scholar” and retried at the
    end, one after another, up to 30 s apart, in four rounds: 900 papers took about 7.5 hours a round.
  - **What Semantic Scholar adds:** an arXiv version or a repository copy, which the other services mostly know
    already. Of 30 such papers, 2 had a green copy and none an arXiv version.
  - **Now:** a paper only Semantic Scholar refused is filed with what the other services answered. It goes on
    `to_download_by_hand.csv` with its real reason, the try does not count, and the next download asks again.
    A paper another service refused too still waits for the rounds.
  - **A budget per round:** a round at the end takes at most 30 minutes of spacing, the least-tried papers first.
    The others stay on the watch list for the next “3 · Download”, which says so.

- **The download stopped before its first paper** with `field larger than field limit (131072)`.
  - **The cause:** some repository records (Zenodo, DataCite) give a whole text as their abstract: up to 465,682
    characters. The review list (`candidates.csv`) then held cells Python's CSV reader refuses, and reading it is
    the download's first step.
  - **Reading:** the program now reads cells of any length, everywhere it reads a CSV file.
  - **Writing:** the review list shows the first 10,000 characters of an abstract, marked as cut. The ledger keeps
    every character, and screening reads them all.
- **Python no longer quits unexpectedly when a window is stopped.**
  - **The trigger:** Ctrl-C in the terminal, closing the terminal, or a request to stop (SIGTERM) while a window was
    open.
  - **The crash:** Tk's signal handler shut the window down from whatever thread the signal reached, and Python
    stopped with a fatal error (macOS: "Python quit unexpectedly").
  - **Measured:** 9 times out of 10 with a step running.
  - **Now:** the window's loop ends and the window is closed cleanly; 10 times out of 10 measured.
- **A scrolling area no longer loops.**
  - **Window size:** in a window sized by its content, the scroll bar appeared, the window grew, the bar went, the
    window shrank, without end. The window never settled, and Tk ran out of stack and crashed.
  - **Wrapped text:** the bar narrowed the content, text wrapped onto more lines and the bar stayed; without the bar
    the text took fewer lines and the bar went, without end. The window froze. The content now keeps its width
    whether the bar shows or not.
  - **Closing:** a resize Tk delivered while a window closed no longer raises an error ("Something went wrong").
- **The test suite no longer crashes Python under Tk 9** (Homebrew's Python).
  - **The cause:** checking for a screen made a window and destroyed it at once. Tk 9 was left a "show it" step for
    a window that was gone, and the next window of the run crashed Python.
  - **Now:** the check is made once, safely, and every test's window finishes Tk's pending work before it is
    destroyed.
- **The API keys are kept in `~/MoukhlijMatExtract/.env`.**
  - **The problem:** they were inside the installed package, where `pip install --upgrade` deleted them, and where
    a Python installed for every user could not save them.
  - **Carried over:** keys saved by an earlier version are copied there once, readable by their owner only; the old
    file is left as it was.
  - **The tests:** they never read a person's keys.
- **Ranking and Classification check the main folder first.** A step started after `~/MoukhlijMatExtract` was
  deleted asks to make it again, as the extraction windows do. Before, the ranking failed to write its files, and the
  classification read from a folder that was gone.
- **Windows that fit any screen, with areas to resize.**
  - **Size:** every window and dialog opens sized for the screen it is on: larger on a large screen, never beyond
    what the menu bar and the dock or taskbar leave, with a minimum the screen can hold. A main window opens centred;
    a dialog opens over the window it belongs to.
  - **Lines to drag:** the controls and the tabs (Local extraction, Web scraping, Classification); the ranking's two
    columns of settings; the Verify tab's details and page. A line dragged by hand stays where it was put.
  - **Scrolling:** controls that do not fit scroll, with the mouse wheel or a bar that shows only when needed; the
    main window does the same.
  - **Ranking:** its file buttons have a line of their own, so a narrow window no longer cuts "Open the report"
    and "Open the workbook".
  - **Tests:** the window tests now check that a control is really drawn in view, not merely laid out.
- **No personal e-mail in a shipped job file:** `configs/garnet_nasicon.yaml` carried a contact e-mail. Every user
  would have sent their OpenAlex, Crossref and Unpaywall requests under it. A test now checks each shipped job
  file.
- **Two materials of one table are two values to check.** A value is now known by its paper, page, sentence, number
  and material. Before, the rows of a table share its caption as their sentence, so two materials with the same
  energy shared one check: marking one wrong also left the other out of the ranking, and the Verify tab listed
  only one of them (17 of 915 values were hidden on a real database). No check made before is affected: the
  identity changes only for values that were checked by hand.
- **The Verify tab in a small window:** the counts line has a line of its own (beside the filters it wrapped into
  a column one letter wide that pushed the list out of view); the list and the page share the width; the buttons
  keep their room when the window is short. The Web scraping window's minimum size is now 960 × 760, so the tabs
  under the step buttons are never left without room.
- **The Ranking window in a short window:** a divider separates the settings and the card of the last ranking from
  the ranked materials. The tables keep half the height, and the Rank button stays in view. At 1000 × 640 the
  table had no room left.
- **Classification:** the buttons have a line of their own and the database boxes wrap four to a line, so a
  database per job file no longer pushes "Open the results folder" out of the window.
- **The main window:** each part's description wraps to the room it has, rather than being cut at the card's
  edge. The smallest size holds all four cards and the footer, as far as the screen allows.
- **A file that is not a PDF** (an HTML page saved as `.pdf`, a download cut short at its start) is reported as
  "it does not open as a PDF — the file is damaged or is not a PDF; download it again" instead of PyMuPDF's
  internal message.
- **About & methods** states the exact rule for a PDF that is not the paper (two pages or 1,500 characters at
  least; the title in the first three pages when the text has 800 characters or more; scans are not checked).
- **README:** the first start is described as it happens. The main window offers to make the folder; a terminal
  command makes it on its own.
- **Fetch DOIs:** a job's extra keywords are anchored on its main topic only when most of its queries are about it.
  The garnet/NASICON job no longer appends "garnet" to every NASICON keyword.
- **One DOI list per job:** `mme-dois --job X` saves into X's `doi_list`, and `mme-web run --dois` reads it.
  Before, both used the shared `dois.csv`, so two jobs' DOIs mixed.
- **A job file named on the command line** (`--job configs/my_job.yaml`) is found in the folder the command was
  started from when it is not in `~/MoukhlijMatExtract`.
- **No waiting on services that are down:** a paper refused only by services that did not answer at all is left
  for the next run. Before, the watcher's rounds waited up to 32 minutes for it.
- **The same papers give the same files:** tables and `database.json` are written in paper order, not in the order
  the workers finished the papers, so a release's checksums can be reproduced.
- **The tracked job files** no longer carry a personal e-mail (the window's `MME_EMAIL` is used).
- **One database per job:** without `--output`, `mme-web` and the Web scraping window extract a job's papers into
  the job's own results folder, beside its PDF folder: `WebScraping/web_output` for `WebScraping/papers`,
  `WebScraping/web_output_<name>` for `WebScraping/papers_<name>`. Before, every job went into
  `WebScraping/web_output`, so a second job's papers were added to the first job's database. A folder chosen by hand,
  or with `--output`, is kept.
- **The windows (full review of the GUI):**
  - **Papers saved by hand:** “3 · Download” now runs when the only work left is a PDF in the `by_hand` folder.
    Before, it said "nothing to download" and never took the PDF in. The card counts the PDFs taken in.
  - **Rankings and classes written from a window are recorded** like those of `mme-rank` and `mme-classify`:
    `.mme_done.json` and `run_manifest.json`. Before, a command run with the settings of an earlier ranking said
    "Already ranked — skipped" over the files a window had rewritten with other filters.
  - **The ranking window has the filters of `mme-rank`:** the kind of energy (`--kind`), the flagged values
    (`--include-flagged`) and the classes of a domain (`--domain`). It can now make the ranking of the screening
    (experimental, own work, Arrhenius values).
  - **Evaluate…:** each results folder has its own workbook and scores. A job's database
    (`web_output_<name>`) uses `annotation_web_<name>.xlsx` and `scores_web_<name>/`. Before, the scores of one
    database were shown, and could be scored again, as those of another.
  - **Search settings:** “Reset to defaults” keeps the job's name, PDF folder, DOI list and domain. Before, it
    put back the default job's, so a saved reset made the job share the default DOI list. The form shows the job's
    own PDF folder, not the default one.
  - **Delete outputs…** in the Web scraping window offers the job's own DOI list, PDF folder and results folder.
  - The ranking and classification windows offer the other jobs' databases (`WebScraping/web_output_<name>`)
    without ticking them.
  - The list of papers to get by hand is among the window's CSV files. No message box opens when every paper a
    download missed was got on a later round.
  - **Papers refused for too many requests (HTTP 429)** are now tried again at the end of the download one
    after another, spaced by the slowest pace a service asked for (Semantic Scholar: 30 s), instead of in
    parallel. A line of the Web scraping window says how many wait, which services refused them, the pace they
    asked for and the round. The line stays on the download's card, and what is still refused is left for the
    next download.
  - **Re-screen with the settings…** (the Candidates tab) and `mme-web run --rescreen` decide again the papers
    screened before and not downloaded yet, with the job's settings of now. Before, a setting changed after a
    search ("Also keep papers no free copy is known for", a word) applied only to papers found later.
    `configs/garnet_nasicon.yaml` now keeps the papers no free copy is known for (`propose_closed: true`).
  - **Screening finds a formula however a title writes it:** with spaces (`Li 7 La 3 Zr 2 O 12`, as Crossref gives
    sub-scripted titles), with subscript digits (`Li₇La₃Zr₂O₁₂`) or with `<sub>` tags. A part of a formula
    (`La3Zr2O12`, `Si2PO12`) also finds the doped members of its family (`Li6.4Ga0.2La3Zr2O12`). Formula words keep
    their case. Other words match exactly as before (checked on 53,618 papers: no difference). Screening is about 7
    times faster, which a re-screen of tens of thousands of papers needs.
  - **`configs/garnet_nasicon.yaml`:** 60 more garnet and NASICON topic words (LLZ, LLZNO, LALZO, LGLZO, LZP, LCZP,
    LAGTP, the names with British spellings, doped formulas and the parts of each family's formula). Measured on the
    47,845 papers of the garnet/NASICON ledger (a copy): a re-screen alone proposes 720 more papers (screened before
    with an older word list), the formula matching 35 more, the new words 25 more, and `propose_closed` 2,127 more.
  - **`configs/garnet_nasicon.yaml`, more searches:** 86 more queries (304 in all): the other garnets (Ta, Nb, Te,
    Hf, Sn and alkaline-earth members), each dopant of LLZO and the cubic phase, processing that changes transport,
    stability in air (Li+/H+ exchange, Li2CO3), the NASICON sodium dopants and Na-rich phases, the lithium members
    other than LATP and LAGP, the crystal chemistry of NASICON transport, and the methods used on both families
    (NMR, muon spin relaxation, tracer diffusion, BVSE, neutron diffraction). Four more formula parts for the
    screening (La3Zr1, Te2O12, Zr2Si, Ge2(PO4)3): 9 more papers proposed on the same ledger.
  - **One job per family of solid electrolytes:**
    - The 12 families: garnet, NASICON, LISICON / thio-LISICON, LGPS-type, argyrodite, thiophosphate glasses and
      glass-ceramics, perovskite (LLTO), anti-perovskite, halide / oxyhalide, complex hydride / closo-borate,
      β-alumina, and LiPON / oxide glasses.
    - Each family has its own queries (86–273: hand-written ones about its chemistry, and each of its main names with
      every transport measurement and method), its own topic words (names, abbreviations, formulas and the parts of
      formulas that find the doped members), and exclusion words for its usual noise (halide-perovskite solar cells,
      hydrogen storage, mineral garnets, …).
    - Each family has its own DOI list, PDF folder and database.
    - They ship in `WebScraping/averageScrap/families/` and are copied into `~/MoukhlijMatExtract/configs/` when
      missing. `scripts/families/make_family_jobs.py` writes them from one description per family.
    - `configs/garnet_nasicon.yaml` now holds every garnet and NASICON query: 532.
    - **Eight more families** (20 in all):
      - `nitride` (Li3N, nitridophosphates, nitridosilicates, amides and imides);
      - `fluoride` (Li/Na fluorides, oxyfluorides, the fluoride-ion conductors);
      - `mixed_anion` (oxysulfides, sulfide-halides such as Li7P2S8I, nitride-halides);
      - `oxide_chemistry` (niobates, tantalates, zirconates, aluminates, borates, silicates, germanates, tungstates,
        molybdates);
      - `oxide_structure` (spinel, pyrochlore, scheelite, brownmillerite, olivine-related);
      - `polymer` (PEO and other polyethers, polycarbonates, gels, single-ion and block-copolymer electrolytes);
      - `hybrid` (polymer-ceramic composites, MOF, COF, plastic crystals, ionogels);
      - `multivalent` (Mg²⁺, Ca²⁺, Zn²⁺, Al³⁺, Sc³⁺ conductors).
    - **Each family job also asks for:**
      - the older names of fast ion conduction ("fast ion conductor", "superionic conductor");
      - the transport mechanisms (concerted migration, vacancy and interstitial mechanisms, paddle-wheel, percolation,
        bottleneck size), with matching property words.
    - **Each job states its kind**, so crystal-structure types, chemical families, composition systems, material
      classes and mobile-ion groupings stay apart. It also states its prototype and space groups.
      `docs/FAMILIES.md` lists them all.
    - **Screening:** a formula word is no longer found inside another element. `Li3N` does not match `Li3NbO4`.
      Spaces before a word are kept when formulas are joined back together. On the garnet/NASICON ledger, one paper
      fewer is proposed.
    - **`configs/` and `docs/` in the user's folder.**
      - The repository's `configs/` (all 16 job files) and `docs/` (the user's documents) are the only copies.
        The build copies them into the package (`setup.py`, `MANIFEST.in`), and the duplicate `default_*_job.yaml`
        files and the `families/` folder are gone.
      - On start, every command and window copies them into `~/MoukhlijMatExtract/configs` and
        `~/MoukhlijMatExtract/docs`. A job file is made only when missing, never written over; a document is brought
        up to date. `docs/RELEASING.md`, for the maintainer, is not copied.
    - **The main window looks after that folder:**
      - A line under “Create / Open the main results folder” says what is missing, if anything: the folder, job
        files, documents.
      - **Restore the job files** makes them again; a job file you edited is kept.
      - **Open the documents** opens `docs/`.
      - At start, and before a part opens, a small window warns when the folder or its job files are missing, and
        offers to make them. Answering “No” leaves the part closed.
    - **`~/MoukhlijMatExtract` deleted while a window is open:** the next step of the Web scraping or Local extraction
      window says so and offers to make it again (the folders, job files and documents), then goes on in it. The web
      window opens a new ledger there. Before, the step worked on in the deleted folder, and its ledger was lost.
    - **`make` keeps the developer's `.venv` up to date:** when `pyproject.toml` or `setup.py` changes (a new part),
      the next `make gui`, `make web`, … registers the package again (`pip install --no-deps -e .`, nothing
      downloaded), so `mme-gui` keeps working from any folder.
    - **A fresh install gets every job file:** “Create the main results folder” (hub), the Web scraping window,
      `mme-web` and `mme-dois` all make `~/MoukhlijMatExtract/configs/` with every shipped job. A shipped job named
      before it exists (`mme-web run --job configs/halide.yaml`) is made first, and is extracted into its own
      `web_output_halide`.
  - **A new look for every window:**
    - a header band with the program's emblem (a crystal unit cell), the window's title, what it does and the version;
    - bordered cards with a status line for each part in the hub ("database: 647 papers, …");
    - striped tables with bold headings;
    - a footer that states what the program commits to (legal sources only, each value traced to its sentence and
      page, each run recorded).
  - **About & methods** (hub, every window and their footer) shows, from the program itself:
    - the version, the commit and the licence;
    - how to cite it (from `CITATION.cff`, with BibTeX);
    - the method step by step, and the rules on sources and records;
    - the accuracy measured on this computer, from the evaluations scored here (with their 95 % intervals), and
      "not measured yet" when there are none;
    - the environment, as a run records it, with a button to copy it for a Methods section.
  - **The Activity tab holds every line of a step:** what the engine logs while a step of the window runs (Fetch
    DOIs, the search, the download, the extraction) is shown there as well as in the strip at the bottom.

- `make help` no longer lists options `mme-eval reference` does not have (`ESTIMATE=`, `GOLD=`, `PDFS=`, `OUT=`).
- `mme-local gui --domain` is passed to the window's extraction.

The fixes below come from a hand check of 60 random activation energies of the legal web database
(November 2026). 14 of its 23 errors are fixed. On 30 other papers, extracted with the old and the new code,
one row of 123 changed, for the better.
- **Measured vs computed:**
  - A measured value quoted in a sentence about a computed one ("The calculated E_a of 0.27 eV agrees with
    the 0.28 eV derived from impedance measurements") is now experimental: a value inside a comparison takes
    its origin from the comparison when that names a method.
  - "Calculated to be" and "calculated as" no longer make a value computed; discs count as specimens.
- **Previous work:** "previous AIMD", "previous predictions" and "previously calculated" now mark a value as cited.
- **Which material a value is for:**
  - A material named only to compare with ("compared with the result of Li10SnP2S12") no longer takes the
    paper's own value.
  - A citation right after a value closes its statement: in a table run into text, the next row's material
    no longer takes the value before it ("… Ea ~ 0.35 eV [17] Li6.5La3Zr1.75Te0.25O12 …").
  - The Kröger–Vink symbol of a vacancy ("VLi", "VNa") is no longer read as a formula ("LiV").
- **Surface values:** a computed value whose sentence names only a surface (or only a grain boundary) is given
  that component instead of the bulk.
- **Numbers that are not results are dropped:** the spread of a distribution ("σ ≈ 0.69 eV"), a discrepancy, and
  the bounds of a prior ("p(Ea) ∼ U(0, 0.5 eV)").
- **More comparisons are recognised** ("compares favourably with … the LLZO garnet", "lower than typical values
  reported for undoped LLZO"), so the material compared with no longer takes the value.
- **Formulas:**
  - Square brackets inside a formula are read ("Li6.5[P0.25Si0.25Ge0.25Sb0.25]S5I").
  - A formula split by a space is joined ("Li1.3 Ga0.3Ti1.7(PO4)3", "Li1.3Ga0.3Ti1.7 (PO4)3").
  - The inside of a formula that cannot be read whole ("SeO3" of "LiM(SeO3)2") is no longer taken for a material.
- **NMR relaxation** ("SLR rates", "spin-lattice", relaxometry) counts as a measurement; a value given for "X = Cl,
  Br" no longer falls back on the paragraph's material.

## Development version — November 2026

### Added

- **Tables printed without ruling lines** — most journals' — are read: found under their "Table N" caption,
  their columns from the alignment of the text (`LocalExtraction/tables.py`), a header on two lines joined.
  On 120 random papers of the web database the values read from tables went from 13 to 62. The text of a
  table is no longer read again as sentences, where its cells ran together. Units in square brackets or
  after a slash ("σ [S cm−1]", "Ea / eV"), a subscript put after the unit ("E (eV) a"), and a column of
  materials headed "Samples", "Nominal composition", "Chemical formula" … are read; a formula a cell spaces
  out ("(Li 0.375 Sr 0.4375)(Ta0.75Zr0.25)O 3-δ") is put together.
- **`needs_check`** in every quantity table: "no", or "yes: <reasons>" — out of range, unusual formula,
  doped sample, material from another sentence, table text, low confidence — for the values most worth a
  person's look (`LocalExtraction/review.py`). A database of an earlier version gets the column when it is
  brought up to date; nothing is extracted again.
- **Evaluate…** in the Local extraction and Web scraping windows, next to the extraction: the three steps of
  `mme-eval` on that window's results — make the workbook (papers drawn at random), check the values (the
  user's part), compute precision, recall and F1 — with the last scores shown when it opens, and a re-score of
  a newer extraction against the same checks. `mme-eval sheet` / `score` and the window share
  `Evaluation/steps.py`, so they give the same numbers.
- **The computer stays awake while a long step runs.** A download of thousands of papers, or an
  extraction, stopped each time the computer went to sleep while idle (a run of one day took several).
  Downloading, extracting and the web search now keep it from sleeping (macOS: caffeinate; Windows:
  SetThreadExecutionState; Linux: systemd-inhibit), and let it sleep again when they end; the screen may
  still turn off.

- **A worked example** (`examples/`, `make demo`): two open-access CC BY papers, taken through extraction,
  ranking and classification with no network; `examples/expected_values.csv` lists the values this version
  extracts, and a test checks them.
- **Mixtures inside mixtures** — "(100−x)(0.75Li2S·0.25P2S5)·xLiBH4", "50(0.75Li2S·0.25P2S5)·50LiBH4",
  "xLiI·(100−x)(…)" — are read as one material: at a stated x, that member with its composition.
- **A value of x pages after the series** ("The x = 50 samples …") goes to that member when the paper has
  named only one series this x fits (`material_link` = `paper_series`).
- **Only legally obtained papers in a published dataset.** `mme-release` releases a web paper when the record
  of the legal source it was downloaded from is kept with it, and the authors' own PDFs (part 1); it leaves
  out — of the databases, and of the ranking and the classification, made again without them — any paper
  the log of an earlier downloader records as coming from a shadow library, and any downloaded PDF with no
  record of its source, listing them by DOI in `excluded.csv` and in the datasheet (`--keep-unrecorded`
  keeps them, for a private copy).
- **docs/LIMITATIONS.md**: what the program does not do well, with the measurements (recall against the
  curated databases, values only in figures, compositions, units, components, provenance, platforms).
- **CI on Windows and macOS**, and a job that installs the built wheel in a clean environment and runs every
  command from outside the source folder, and checks that no `.env`, ledger or test is shipped.
- **mme-eval reference** (`make eval-reference`): recall against curated databases — OBELiX and the
  Liverpool Ionics Dataset, downloaded at run time from their publishers — on their own papers: their
  legal open copies are fetched into `Evaluation/reference/papers/` (PDFs added by hand are read too),
  extracted apart from the user's databases, and each curated entry is looked for among the extracted
  ionic conductivities (composition, value within 0.1 decade / 2 %, temperature). Report and every entry.
- **mme-eval score --predictions** (`PREDICTIONS=`): other tools' values (ChemDataExtractor, …) for
  the annotated papers, scored the same way, side by side in `comparison.md`, with the F1 difference, its
  interval and a p-value from a paired bootstrap.
- **Reproducibility.** `requirements.lock`: the exact versions the results were made with (`make lock`,
  `make install-locked`). `run_manifest.json` in every results folder — extraction, ranking,
  classification, evaluation, release: one entry per run with the command, settings, software version and
  git commit, spaCy language model, Tesseract, Python and package versions, counts, and the rows and
  SHA-256 of every file. `papers.csv` gains `extracted_with` (the version and language model that read
  each paper). A missing language model is now said aloud instead of silently falling back.
- **The data dictionary**: every table and column described in `LocalExtraction/schema.py`, written next to
  each database (`data_dictionary.csv`, a `data_dictionary` sheet of `database.xlsx`) and as
  `docs/DATA_DICTIONARY.md` (`make dictionary`); a test fails when a column is not described or the
  document is out of date.
- **mme-release** (`python -m Release`, `make release`): the dataset in one folder and one `.zip`, ready
  for Zenodo — every value of every paper; the text copied from a paper only where its license lets
  anyone share it (CC BY, CC0, public domain), elsewhere the reason and the page to read it on; the data
  dictionary, the run manifests, `requirements.lock`, a datasheet (README.md, after "Datasheets for
  Datasets", its collection section filled in from the job file) and `SHA256SUMS`. `--finish` seals a
  release again once its README is completed; `--keep-text` keeps every text (not for a public deposit).
- `.zenodo.json` (the software's record for Zenodo); Python 3.13 in the classifiers and CI.
- **`mobile_ion`** in the tables of the four transport quantities: the species that moves (Li+, Na+, …,
  O2-, electron, or another element such as Co of a cathode's cross-diffusion), read off the value's
  sentence, else from the composition and the paper's main ion, with its `basis` ("ion: stated (…)" /
  "assumed (…)"), counted in `n_assumed`.
- **`plausibility`** in the same tables: `in range`, or `check: …` for a value outside the range known for
  ion conductors (0.05–1.5 eV, 1e-12–0.1 S/cm, …) or carried by another species than a conducting ion.
  **The ranking leaves those values out** (a 0.01 eV misreading ranked first; the activation energy of
  Co diffusion in LLZO was ranked as LLZO's); `mme-rank --include-flagged` (`make rank INCLUDE_FLAGGED=1`)
  keeps them. The ranking's filters now read "all values in range" by default.
- **`equation_basis`** in `equations.csv`: `written in the paper`, or — for a sentence that only names the
  law ("Arrhenius plots of …", 9 rows in 10 before) — the law's standard form, the sentence kept in
  `context_sentence`. Rows already in a database are answered the same way when it is next written.
- Because of these three columns, a database written by an earlier version is rebuilt on its next run
  (as for every new column: the old files are kept in `previous_<date>/`), which also applies the formula
  fix above to every paper.
- **mme-eval — the accuracy of the extraction** (`python -m Evaluation`, `make eval-sheet`, `eval-score`,
  `eval-agree`). `sheet` draws papers at random (seeded, with and without extracted values) and writes an
  annotation workbook: every extracted value to mark correct / partly / wrong with drop-down lists, a sheet
  for the values missed, a link to each PDF, a guide; it never replaces a workbook already there. `score`
  gives precision, recall and F1 per property and overall at the value and the record (value + material)
  level, with 95 % bootstrap intervals over papers, the accuracy of the component and origin, the
  calibration of the confidence column (ECE, Brier), precision by text / table, the errors named, and
  every false positive and negative with its sentence; with `--source` it scores a newer run against the
  same reference. `agree` gives Cohen's kappa and the F1 between two annotators. Values are compared with
  a tolerance (1 % for activation energies, 2 % on a log scale for conductivities and diffusion
  coefficients), materials by composition (Li6PS5Cl = Li12P2S10Cl2), units converted (meV, kJ/mol, mS/cm,
  S/m, m²/s, …).
- **☰ Manual** — a button beside Requirements in the main window: every command with all its options
  (`mme-gui`, `mme-local`, `mme-dois`, `mme-web`, `mme-rank`, `mme-classify` and their windows), each with
  its `python -m` form and its `make` shortcut, typical runs, the `make` shortcuts read from the Makefile,
  a list of sections to jump to, Find and Copy all. The options are read from each command's own `--help`
  in the background (the window opens at once, then fills in; once read they stay for the session), so
  the manual cannot fall out of step with the program.
- **Open the results folder** and **Browse the CSV files…** in the window of every part (Local extraction,
  Web scraping, Ranking, Classification). The browser lists every CSV file of the part's results folder
  and its subfolders (for web scraping, also the review list and the DOI list), with size and date; a
  file is read on a working thread — the window never waits — and shown a page at a time (100 to 5,000
  rows; first, previous, next, last, go to row), so big files browse as quickly as small ones; a search
  over every column and a sort by any column (numbers as numbers) run on a working thread too; the
  selected row is shown in full. Files are only read. In the Ranking window the two buttons replace
  "Open the folder", which could be used only once a ranking had been written in the same session.
- **After 2 · Search, download the papers proposed** — a box in the Web scraping window: the search goes on
  by itself into the download and, with **then extract them**, into the extraction (one click from the
  search to the database). Stopped or failed, the search goes no further; with nothing proposed, the log
  says so (no window to close).
- **Every command, with every option, in the Makefile**: `make help` lists them; an option is written
  `NAME=value` after the target (`make local WORKERS=8 OFFLINE=1`, `make rank COMPONENT="grain boundary"
  TOP=20`), a switch `NAME=1`; only what is on the make command line counts. New targets: `local-rebuild`,
  `web-check`, `web-fetch`, `web-extract`, `web-dois`, `version`, and `<part>-help` for each command's own
  help; `make test` takes `K=`, `TESTS=`, `VERBOSE=1`, `FAST=1`, `ARGS=`.
- **Clear the log**, at the top of the *Activity* tab of the Web scraping and Local extraction windows:
  empties the activity log and the log strip at the bottom of the window. Only what is shown is
  cleared — no result, ledger or file is touched — and what a step writes next appears as before.
- **1 · Fetch DOIs, then 2 · Search** (the steps renumbered: 3 · Download, 4 · Extract). Fetch DOIs is a
  button of its own, before Search; it saves the DOIs, and the window shows how many are saved and when
  they were fetched ("2 · Search uses: 40,825 DOIs saved … · 233 keywords saved"). 2 · Search fetches
  none itself: it searches with the saved keywords and the saved DOIs — checked like the keyword results
  — and says so when no DOI is saved yet (it then offers to search with the keywords only). Its steps
  show under the buttons: ▶ the one under way, ✓ those done. In the terminal, `mme-web` still does both
  in one command when `search.collect_dois: true`, and prints its steps. Stop (or Ctrl-C) during Fetch
  DOIs keeps what it collected; Fetch DOIs no longer takes over Ctrl-C inside another step.
- **The watcher** (web scraping): a search of one keyword in one source, or the download of one DOI,
  that a site refused — too many requests (HTTP 429), busy (5xx), no answer — is no longer taken for an
  answer. It goes on a watch list kept in the ledger, is checked again after 2, 5, 10 then 15 minutes
  (the status line counts down; Pause and Stop work during the wait), and what is still refused is
  checked first by the next run. A refused try does not count against a paper's three tries; six
  refusals of one check give it up. Each step ends with the watcher's report — keywords and searches
  checked, DOIs checked and how they ended, what a later try brought, what still waits, for this run
  and in total — in the log and on the card (*keywords checked*, *DOIs checked*, *waiting*).
  Fetch DOIs re-asks its refused keyword searches the same way and reports its totals.
  This also fixes a paper whose lookups were all refused being marked *closed — no legal copy*: it
  is now *waiting*.
- **Eleven more places to search, three more to find a copy** (web scraping, now 25 search sources and
  17 copy sources; each tested against the live service, November 2026):
  - without a key: **Zenodo**, **DataCite** (repository and research-centre DOIs), **PLOS**, **NASA NTRS**,
    **Figshare** (university repositories; supporting-information files left out), **OSF Preprints**
    (ECSarXiv, engrXiv, …, through SHARE), **LA Referencia** (Latin America and Spain), **theses.fr**
    (French doctoral theses, with their full text in HAL when public);
  - on request: **The Lens** (`LENS_API_TOKEN`: institutional subscription or non-commercial trial),
    **Dimensions** (`DIMENSIONS_API_KEY`: free for research, on application), **BASE**
    (`BASE_ACCESS=yes` once BASE has registered your network). Their lines are in the `.env` file, empty,
    with where each is had; a source without its key is skipped, as before;
  - copies: the **publisher's page** of an open-access journal (MDPI, Frontiers, PLOS, BMC, Nature
    Communications, RSC Advances, …; robots.txt of the publisher respected), **Zenodo** and
    **DataCite** (repository copies registered under the article's DOI);
  - a repository page found by a second source is kept beside the first source's page (new ledger
    column `copy_pages`, added to an existing ledger by itself) and tried as `repository`;
  - licences written with a version (`cc-by-4.0`, `cc0-1.0`) are spelled like the others (`cc-by`, `cc0`).
  Not added, and why, is in `WebScraping/averageScrap/README.md` (bot checks, no interface for programs,
  paid databases, shadow libraries).
- **Pause / Resume** next to Stop in every window (local extraction; web search, download and extract).
  What is under way finishes, then the step waits; nothing is cut halfway through a download.
- **Waiting for the internet**: when a web request fails and the computer is offline, the step says
  "No internet connection — waiting for it to come back", checks every 10 s, then sends the same
  request again — instead of every paper of the outage failing at once (and a site's robots.txt that
  could not be read while offline closing that site for the rest of the run). Local extraction still
  works offline: its metadata lookups do not wait.
- **Buttons that answer the mouse**, in every window: a button lights up (blue tint) under the mouse with a
  hand pointer, turns deep blue while pressed, and fades when it cannot be used. The button of the step
  that is running stays blue until the step ends (Pause stays blue while paused), so the window always
  shows which button was pressed. The colours follow the system's light or dark appearance; every other
  widget keeps its native look.
- **When papers are not found**, the download says why in a message. If Unpaywall refused the contact
  e-mail (a made-up or mistyped address — it answers HTTP 422; before, this was silent and every paper
  came out "not found"), it says so and offers to open **API keys…** to set your own academic or
  professional address. Otherwise it lists the papers without a legal copy and what can still help: the
  Elsevier and Wiley keys, the university network or VPN, the library or the authors. (Another real
  e-mail would not help: the open sources answer every real address the same.)
- The hub (`mme-gui`) ends with an "About" section: what the project does, who made it, how to
  cite it, its version and license, and links to the repository and the author's e-mail.
- A **Delete outputs…** button for each part, in the hub (`mme-gui`) and in each part's window.
  It lists what the part wrote (with file counts and sizes), deletes only what is ticked, and
  moves it to the Trash (new dependency: `Send2Trash`). Inputs (your PDFs, the job file, the API
  keys) are never offered; a part that is running — or the web window holding its ledger open —
  cannot be emptied until it is done.
- Work already done is skipped, with a message, instead of being done again:
  - `mme-local` / the extraction of `mme-web` print `Already extracted: <file> — skipped.` for each
    PDF already in the database.
  - `mme-web` skips a search a source answered in the last 30 days (`--refresh` runs it again),
    an `ids_file` entry already in the ledger, and prints `Already fetched` for each paper already
    downloaded. A PDF already in `WebScraping/papers/` (also one named after its DOI) is used
    instead of being downloaded again.
  - `mme-rank` and `mme-classify` print `Already ranked` / `Already classified` and stop when the
    databases, options and code have not changed since the last run (a `.mme_done.json` in the
    output folder records it); `--force` runs them anyway.
- `mme-gui --help` and `mme-gui --version`, like the other commands (before, they opened the window).
- The README describes the project and holds a full user manual: installation (pip or source, in a
  virtual environment), each of the four steps from the window and from the terminal with their
  options, the output files, the ranking classes, and troubleshooting.

- **Search settings…** — the settings of the web search (`configs/sse.yaml`) as a form, in the Web
  scraping window (it replaces **Edit…**). It offers only what
  may be changed, each number within bounds (results per source 1–1000, downloads at once 1–8, largest
  PDF 1–500 MB, minimum score 0–20), sources and properties as boxes to tick, marks a source whose key
  is missing, keeps the file's comments and `# headings`, and has **Reset to defaults**. The folder of
  the PDFs and the job's name are shown as fixed. A window whose step is running opens it once the step is done.

- A **results browser**: **Results…** next to each part in `mme-gui` (and **Browse every table** in
  the extraction windows and on the results cards) opens every table of the part — the list of tables
  with their row counts, every column of the chosen one, a search over all columns, sorting, and every
  cell of the selected row; for the web part also the candidates of the search; for
  the ranking each component's tables; for the classification its summaries.
- A **results card** at the end of every step of every window: the outcome (done, with problems, stopped,
  failed, nothing new), the time it took, tiles with the numbers, the main findings (the lowest
  activation energies, the top materials, the largest classes — each with its article) and buttons for
  the next step. The window rings when a step ends.
- The **article title in every results CSV**: `title` after `paper_id` in every table of the extraction
  databases and of the class folders; `articles` (and `source_title`) in the ranking's and the
  classification's tables of materials. An existing database gets the
  column from its papers.csv, without extracting again. The window's table of activation energies shows
  the article instead of the file name.
- The in-app guide (the **Requirements** button of `mme-gui`) tells of Search settings, Pause, the main
  results folder, the results cards, the skipping of work already done and Delete outputs.
- **Create / Open the main results folder** in the main window (`mme-gui`): it makes
  `~/MoukhlijMatExtract` with every part's folders, then opens it. The main window no longer makes the
  folder by itself when it starts; opening a part still does.

### Changed

- **Web scraping uses open sources only.** The web window searches, reviews, downloads the legal
  open-access copies and extracts them; the **2 · Web scraping** button opens it directly. The DOI collector
  (Fetch DOIs, `mme-dois`, `make doi`), which asks only open indexes (OpenAlex, Crossref, Semantic Scholar,
  arXiv), is its **1 · Fetch DOIs** step. The `[scrape]` extra and the need for Google Chrome are gone.
- **License: GNU AGPL-3.0-or-later** (was MIT). MoukhlijMatExtract reads PDFs with PyMuPDF, which is
  licensed under the AGPL-3.0; a program built on it must be shared under the same terms, so the MIT label
  did not hold. `LICENSE`, `pyproject.toml`, `CITATION.cff`, `.zenodo.json`, the README and the windows say so.

- `mme-eval sheet` draws only the papers `mme-release` would publish (a recorded legal copy, or the authors'
  own PDFs), so precision and recall describe the deposited dataset; `--all-papers` draws from every paper.
- The ChemDataExtractor baseline reads each PDF in its own process, two at a time (about 3 GB each), stops a
  paper after an hour (`--timeout`) and goes on where a stopped run left off.
- **The ranking ranks each transport component on its own** — bulk, grain boundary and total — each
  with its own ranks and classes, written to `results/bulk/`, `results/grain_boundary/` and
  `results/total/` with `results/summary.csv` beside them. Before, a material's Ea was the median of its
  values of every component together. The window has a tab per component; the terminal shows each
  ranking under its own heading; each report names its component. `--component` ranks one only. The
  single mixed ranking an earlier version left at the top of `results/` is taken away.
- Windows open at a size that fits the screen and can be made smaller; the header's controls stay
  visible when a window narrows.
- Hints and status lines are readable in dark mode (they were dark grey on a dark background).
- A lookup service that does not answer at all (after its retries) is left alone for the rest of the
  run at once, instead of after three papers: OSTI timing out cost over two minutes a paper.
- The job loader refuses numbers outside those bounds, with the setting named.
- Each command's help shows the command it was started with (`usage: mme-rank …`) and points to its
  window as `mme-rank gui`, `mme-classify gui`, … (`python -m …` still works and is shown when used).
- **Existing data: add to it, or start a new database — the user chooses.** When the results folder
  already holds data and there are new PDFs to read, Local extraction asks: **Add the new articles to it**
  or **Start a new database** (the present files moved to `previous_<date>/`, nothing deleted, every PDF
  read again), or Cancel. A database of an earlier version is no longer rebuilt as the only way on: when
  every column it lacks can be worked out from its rows (moving ion, plausibility, `extracted_with`,
  `equation_basis`), "Add" brings its tables up to date in place — nothing extracted again, a copy kept in
  `previous_<date>/` — and adds the new articles (`StrictExporter.upgrade`). Web extraction asks the same
  when its database comes from an earlier version. In a terminal `mme-local` / `mme-web` ask a/n/q; a
  script keeps the data and adds to it; `--rebuild` starts a new database without asking. The benchmark
  (`mme-eval reference`) always re-extracts what an earlier version read.

### Fixed

- **A material named in a role that is never the measured sample took the value next to it**: the electrode
  of a battery ("NCA//Li", "a LiFePO4 full cell"), a reagent ("NaH2PO4 as a new phosphate source"), the salt
  of a CMC or chitosan electrolyte, a group of a longer name ("TpPa-SO3Li" read as LiSO3). Such a value is
  now kept without a material.
- **Rows of a series table whose formula could not be worked out** ("LATP-xSn (x = 0–0.4)") all took the one
  formula of the caption, and the rows of a table of fillers took the filler's: they are left without one.
- **The hydrogen count of a hydride** ("Li3BN2H8", "Li4BN3H10") was cut off as if it were a citation number.
- **A multiplication sign lost by the PDF made a value up to 9 times too small.** Some publishers' fonts give
  "×" as an invisible control character, or as nothing at all: "1.15 × 10−4 S/cm" was read as 10−4 S/cm. The
  sign is put back between a number and its power of ten (70 conductivities of the web database were
  affected; extract again to correct them).
- **Formulas with fractions of two digits** ("Li3/8Sr7/16Ta3/4Hf1/4O3") were cut short ("Sr7Li0.375"); they are
  read whole.
- **A table column that names the series variable in brackets** ("Content of Sr (x)") now gives each row its
  member of the caption's series (Li6.8La2.95Sr0.05Zr1.75Ta0.25O12 for x = 0.05), not the general formula.

- A lone "xLiBH4" (a part of a mixture whose other parts were not read) was taken for a series, and its
  x = 50 member for LiBH4.
- The general formula of a series with a group times x was written "Li7-xBxPH(4.0)*(x)S6-x"; it is
  "Li7-xBxPH4xS6-x".
- `mme-local --version` and `mme-web --version` warned that no spaCy model is installed (and loaded it):
  the warning now comes when an extraction starts.
- Broken links between the READMEs (renamed headings, paths one folder short).
- Unused imports reported by pyflakes.

- `mme-release` released no paper that an earlier downloader had taken from a shadow library, even after a
  legal copy of it was downloaded again: the legal source recorded with the copy extracted now comes first.
- **Conductivities in S/m** (and mS/m, µS/m) were not read: "0.12 S m−1" is 0.0012 S/cm now.
- **Composition series.** A value given for one member of a series is that compound's: with the paper's own
  label of the series and x ("LLBZT with x = 0.1" → Ba0.1Li6.6La2.9Zr1.5Ta0.5O12), with x in a sentence
  after the one naming the series ("For x = 0.25, …"), and in a table with a column of x values under a
  caption naming the series.
- **The component of a conductivity column**: "σ bulk", "σ g" (grain), "σ gb", "σ_GB", "σ tot" headers gave
  no component (it was assumed); they give bulk, grain boundary and total now ("σT", σ × T, does not).
- **A PDF already in the folder was taken as fetched**, whatever its source: a copy with no record of a legal
  source (put there by hand, or by an earlier tool) is no longer; a legal copy is looked for and replaces it.
- **Installed with pip, checked as a new user would** (the wheel installed into a clean environment, run
  from another folder with an empty home): every command and option works. Fixed on the way:
  `mme-eval sheet` crashed when the papers drawn had no extracted value; the manual showed each command as
  `python -m LocalExtraction …` instead of `mme-local …`; `--version` was missing from four commands and
  `mme-rank` reported "SelectingTopMaterial 1.0.0" (also written into its workbook and JSON as the program
  that made the ranking) — every command now prints "MoukhlijMatExtract <version> (<command>)", and every
  part records the package's version; a release made without `requirements.lock` (a pip install has none)
  now records the installed packages, pinned, in its place.
- **A damaged PDF entered the database empty**: a download that stopped part-way (no page can be read)
  was recorded as a paper with no material. It is now reported as failed — "the file is damaged or
  incomplete; download it again" — and kept out of the database.
- **The DOI of a web PDF named after it**: when the PDF prints no DOI and its source left no record, the DOI
  its file name gives (`10.1002_aenm.201570133.pdf`) is looked up, and kept only when the work it names has
  its title printed on the first page.
- **mme-release** says which database it leaves out (no papers.csv, or a rebuild not finished) and warns
  when a database is only partly rebuilt, instead of releasing without it or with part of it silently.
- **mme-eval score**: the columns of the summary stay aligned with long property names.
- **Python 3.11**: `Release/release.py` used quotes nested in an f-string, which only Python 3.12+ reads
  (the package states 3.11): `mme-release` would not start on 3.11.
- **Ranking and Classification** say when a database they read is only partly rebuilt (a run was stopped).
- **No window freezes** (each measured with a 50 ms heartbeat under the real event loop, every button
  pressed): the Local extraction window loaded the PDF reader and the language model to open (3.6–5.8 s
  frozen) — they are loaded by the run's own thread now; the hub loads pandas and each part's code behind
  itself, so every window opens in 0.2–0.3 s (was 0.7–1.2 s); the Results window reads its tables on
  another thread (was 1.3 s frozen for the web database, growing with it) and shows at most 5,000 rows at
  once (a 40,000-row DOI list froze it 2.4 s; the search finds the others); the ranking runs on its own
  thread (it froze the window while the databases were read and the files written); the unit registry is
  built on first use. Longest freeze left: 0.8 s, while an extraction keeps the processor busy.
- **Elsevier's first page taken for the paper**: for a paper the subscription does not cover, Elsevier's API
  can answer with the article's first page only — dense enough to pass the PDF check. A one-page PDF from
  Elsevier is now refused ("only the first page"), and the paper stays to be fetched another way.
- **Closed papers refused off the university's network are said, and not given up on.** The API keys
  window says, on the Elsevier and Wiley cards, that their keys download the closed papers only on the
  university's network (campus or VPN) — or, for Elsevier, with the institutional token. A refusal (HTTP
  403) reads "not entitled" with the same advice, the end of a download counts these papers and says why,
  and Check setup says when the Elsevier key has no institutional token. Such a refusal no longer counts as
  one of a paper's three tries: three downloads from home used to give up on papers that the university's
  network would have got.
- **Results window**: "Open the paper at doi.org" works on every row of a paper — a value, a material —
  not only on the Papers table (the DOI is taken from papers.csv by paper_id).
- **Windows**: a Tk variable freed by a worker thread (extraction, download) is released on the main
  thread, instead of calling Tcl from that thread ("main thread is not in main loop" when a window closed
  while a run went on).
- **Conductivities in inverse ohms were not read**: "Ω−1 cm−1", "(Ω cm)−1", "ohm-1 cm-1", "mho/cm" — the unit
  of most papers before ~2010 — gave no value; they are read as S/cm now. Found by comparing with OBELiX.
- **A publisher's symbol font read as other letters** (Wiley-VCH): "2.9Õ10¢9 W¢1cm¢1" is 2.9 × 10−9 Ω−1 cm−1;
  the times sign, the minus and Ω are put back where they stand in a value.
- **`raw_value` was stored as Python text** — `('1.65', 'eV')` — in every value table; it is now as the
  paper writes it (`1.65 eV`). The rows already in a database are rewritten so when it is next written.
- **Formulas whose subscripts the PDF set apart were cut**: "Na 3 PSe 4" was read as the material `PSe`,
  "Li 6 PS 5 Cl" as `PS`. The text is now put back together before reading ("Na3PSe4",
  "Li6.4La3Zr1.4Ta0.6O12", "Li1.3Al0.3Ti1.7(PO4)3", "LiNbO3"), and only where it is a formula: prose, units
  ("LiPON 2 µm"), XPS lines ("Ni 2 p") and acronyms ("SI 2") stay as they are.
- A window test of Pause waited a fixed 0.2 s for the status to change and failed under load; it now
  waits for the change.
- **`mme-rank --help` and `mme-classify --help`** (and their `gui --help`) created `~/MoukhlijMatExtract`
  and its folders before printing; the folders are now made only once the options are read.
- **`mme-dois --help`** named itself `get_dois.py`; it now says `mme-dois` (or its `python -m` form).
- **The commands in the Requirements guide** were shown in a proportional font: `("TkFixedFont", 11)` is
  read by Tk as a family that does not exist. They now use the platform's fixed-width font.
- **The Web scraping window opened in 3.75 s** with a reviewed list of 31,842 papers: it read the review
  list's decisions one database query per row, then every paper, on the window's thread. The decisions
  are now read in one query (1.5 s → 0.4 s, also at the start of each download), and both are read on a
  working thread: the window is drawn in 1.2 s and the table fills just after, without freezing it.
- **then extract them** extracted only the PDFs the same download brought: a PDF downloaded earlier and
  never extracted (a download stopped, or run without the box) stayed out of the database. It now
  extracts every downloaded PDF not in the database yet. (Checked with the real extraction.)
- The window tests could abort Python ("Fatal Python error: Aborted"): a closed test window left to the
  garbage collector was freed by a working thread of a later test, which Tk does not allow. The windows
  are now freed on the main thread after each test, and a step still under way is stopped and waited for.
- Options of the windows that were accepted and then ignored: `python -m WebScraping gui --job … --output …
  --workers …` opened the window with the defaults (and `mme-web gui` skipped the *Before you start*
  question) — both now open the same window with the options given; `mme-local gui --offline` still
  looked every paper up in OpenAlex — it now reaches the extraction.
- **After Stop the web window could stay on "Stopping …" with every button disabled**, until it was
  closed and opened again. Three causes, all fixed: the window asked whether the step's thread was still
  alive — which it is for a moment after it has said it finished — and, reading it then, kept the
  buttons disabled for good; each log line was written into the log on its own, so a long search left
  thousands waiting in front of the message that the step was over; and the cards and the table read
  the whole ledger (31,000+ papers) on the window's thread after each step. Now a step says itself when
  it is over, the log takes lines in batches and the window empties its queue by time, and the list of
  papers is read once, by the step. Measured on a real search stopped after 10 s / 30 s: the buttons
  are back after 1.7 s / 4.8 s (what was found is scored and saved first), the window never freezes
  longer than 0.35 s, and the status says where things are. The local extraction window had the same
  first fault; fixed the same way.
- **The Web scraping window opened slowly** (5.4 s with a ledger of 31,722 papers, more on a cold
  start): it loaded the extraction (spaCy, PyMuPDF's layout models) before anything was shown, and read
  every paper before drawing the window. Now those load when an extraction or a download needs them,
  the window is drawn first and the list of papers fills it right after (2.4 s in all, the same
  measure), reading the ledger is faster, and filtering the Candidates tab or typing in its search box
  no longer reads the ledger again at each key (1.8 s → 0.09 s).
- **The DOI list of Fetch DOIs is part of the search**, checked like the keyword results. It was used
  only through **Add the DOI list** (or `mme-web --dois`), and then every DOI was marked yes without
  the topic check — tens of thousands of papers, many off topic, would have been downloaded. Now the
  job's `search.doi_list` (`WebScraping/Fetch_DOIs/dois.csv`) is taken in by **1 · Search** and
  `mme-web`; each new DOI gets its OpenAlex record (abstract, open copies) and the same topic score and
  review as the keyword results, and only those on topic are proposed. A DOI-list paper not looked up
  yet (a search stopped, OpenAlex refusing) stays new instead of being declined on its bare title; a
  DOI OpenAlex does not know is not asked again by every search.
- **API keys…** opened from the *Before you start* question did not answer the mouse: the question
  holds the mouse while it waits, so Save, Cancel, the boxes and the scrolling of the keys window did
  nothing. The keys window now takes the mouse while it is open and gives it back when it closes. Its
  list of cards also scrolls with the mouse wheel over a card (the wheel stopped as soon as the
  pointer moved onto one).
- **"Too many requests" (HTTP 429)**, which arXiv answers when one network address asks too much
  (`arxiv: the search for '…' stopped early: HTTP 429`). The client waited only 2, 4 and 8 s, then went
  back to the same pace and ran into the limit again, query after query. Now a 429 is followed by
  pauses of 15, 30 and 60 s (or what the site asks for), that site gets one request every 6 s and
  more (doubled at each new 429, up to 30 s) for the rest of the run, and a source that cuts three
  searches in a row short this way is skipped until the next run instead of costing minutes per
  query. The message says that the search was cut short and is run again next time; what it found
  is kept. Fetch DOIs pauses the same way.
  **arXiv no longer stops**: at its first 429 the arXiv source goes on through OpenAlex's copy of the
  arXiv catalogue (every arXiv paper, with its arXiv PDF) for the rest of the run — in a live test,
  146 and 167 arXiv papers for two queries in about 3 s each — and uses arXiv's own search again
  next run.
- **Stop, then going on** (web window and terminal). Stop could take minutes to end a step while a
  site was slow or rate-limiting — Fetch DOIs retried a `429 Too Many Requests` up to five times with
  waits the button could not reach — and all the buttons stayed grey meanwhile, so the step could not
  be started again. Now:
  - Stop ends a step at once, also in the middle of a web request (its answer is thrown away), and
    every wait between retries (Fetch DOIs, the metadata lookups of the extraction) is one that Pause
    holds and Stop ends; a site's `Retry-After` is followed up to one minute.
  - The same button goes on where the step stopped: **1 · Search** skips the searches already
    answered and runs again the one cut short; **2 · Download** fetches the papers left; **Fetch
    DOIs…** skips the keywords already done. A stopped search says “Search stopped” (it said
    “Search finished”).
  - Ctrl-C in `mme-local` and `mme-web` stops as Stop does: what was finished is saved, the next
    stage does not start, and the same command goes on from there. A second Ctrl-C quits at once.
    Before, the papers already queued kept downloading after Ctrl-C without being recorded, and were
    downloaded again by the next run.
- `mme-rank --component "grain boundary"` matched no value: the database writes `grain_boundary`. Any
  spelling of a component is now understood.
- A class folder with no value of one quantity (e.g. no diffusion coefficient) wrote that table with the
  header `database,material_key`; it now has the table's own columns.
- `mme-classify --help` gave the old folder name (`Crystal and Structure Classification/`) as the
  default output folder; it is `Classification/`.
- `make install` now also installs the project itself in editable mode (`pip install -e .`), so the
  `mme-*` commands run the code of the folder, not an older copy installed earlier.

## Development version — 2026-10-29

### Changed
- Every command now works inside `~/MoukhlijMatExtract`, whatever folder it is started from, and
  creates that folder and its own sub-folders when they are missing (`mme-local`:
  `LocalExtraction/papers` + `local_output`; `mme-web`: `WebScraping/papers` + `web_output`;
  `mme-dois`, `mme-rank`, `mme-classify` likewise; `mme-gui`: all of them).
- The Local extraction window shows its two folders as fixed paths with an **Open** button; they
  can no longer be changed with **Browse…**.

### Added
- Each time the Web scraping window opens, it asks for the user's academic e-mail (required, saved
  for next time), and points to the optional **API keys**.
  Its steps open only once an e-mail is given.

### Fixed
- The job file shipped with the package carried the author's e-mail, which was sent to OpenAlex,
  Crossref and Unpaywall in place of the user's own. It now ships empty, so the user's e-mail is used.
- OpenAlex now asks for an API key to go past the first page of a search. Without one, `mme-web`
  crashed after its first query and `mme-dois` got no DOIs from OpenAlex; both now take the first
  100 results of each search, and the API keys window says what a free OpenAlex key adds.
- The Classification window no longer shows a message box when it is opened before any database
  exists; it says to run part 1 or 2 first.

## Development version — 2026-10-25

The first installable version.

### Added
- **Part 1 · LocalExtraction** — extract structured data from your own PDFs (text, tables, figures,
  equations, OCR) into a database of linked CSVs, an Excel workbook and JSON. No data cell is left
  empty: every value carries a `basis` saying whether it was stated, inferred or assumed.
- **Part 2 · WebScraping** — search 14 open sources (OpenAlex, arXiv, Crossref, Semantic Scholar, …),
  screen, fetch the legal copies and extract them; *Fetch_DOIs* collects a topic's DOIs.
- **Part 3 · SelectingTopMaterial** — rank the materials by activation energy into Superionic /
  Performant / Acceptable / Rejected classes.
- **Part 4 · Classification** — sort the materials by crystal family and structure family, one
  database per class (with bulk / grain-boundary / total sub-classes).
- **One GUI** (`mme-gui` / `python -m mme_gui`) — a hub window with a button for each part.
- Installable package (`pip install .`) with the `mme-gui`, `mme-local`, `mme-web`, `mme-rank`,
  `mme-classify` and `mme-dois` commands; `make` shortcuts; and a test suite run by `make test`.

[1.0.0]: https://github.com/YounesMoukhlij/MoukhlijMatExtract/tree/v1.0.0
