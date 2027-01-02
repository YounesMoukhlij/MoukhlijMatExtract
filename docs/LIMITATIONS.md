# Known limitations of MoukhlijMatExtract

What the program does not do, or does not do well, with the measurements behind each point. Written for
the users of the data and for reviewers. The recall of § 1 can be measured again with `mme-eval` (see
`Evaluation/README.md`); the first precision figures of § 2 come from a check whose judgements are not kept here.

## 1 · Recall against curated databases

`mme-eval reference` looks for every entry of two curated databases of lithium solid electrolytes among
the ionic conductivities MoukhlijMatExtract extracts from the same papers (their legal open copies only).
Measured on 2026-11-08 with the development version of that date, before 1.0.0:

| Database | Papers read | Their entries | Material found | Material and value (0.1 decade) | … within 2 % |
|---|---:|---:|---:|---:|---:|
| OBELiX (Therrien et al., 2025) | 27 | 64 | 35.9 % | 12.5 % | 9.4 % |
| Liverpool Ionics Dataset (Hargreaves et al., 2023) | 11 | 48 | 50.0 % | 6.2 % | 2.1 % |

Before the fixes of that version (composition series, σ-subscript headers, S/m units) the same papers gave
28.1 % / 7.8 % / 4.7 % (OBELiX) and 47.9 % / 4.2 % / 0.0 % (Liverpool).

These recall figures are low for four reasons, most of them out of reach of any extractor that reads text:

1. **Values that exist only in figures.** About 40 % of the curated entries of the papers read (47 of 112)
   are not printed in the text, tables or captions as numbers: the curators read them off Arrhenius plots
   (Liverpool records whole temperature series that way). MoukhlijMatExtract reads text, tables and
   captions — not plotted data. Of the 65 entries whose number is printed, 8 are found exactly.
2. **Compositions named otherwise.** A curated entry gives the analysed composition
   ("Li6.46Al0.15La3Zr1.95O11.86"); the paper often names the sample by its nominal formula, a dopant
   ("Al-doped LLZO") or a label. Such entries count as "material not found" even when the value is read.
3. **Tables that lose their layout.** Some PDF tables come out of the PDF with their rows merged into one
   cell (one Wiley table of the benchmark: nine compositions, three columns, in a single cell); their values
   cannot be paired with their rows.
4. **A small sample.** Only 38 of the ~410 papers of the two databases had a legal open copy that could be
   read (307 of the 343 looked for could not be fetched in that run — mostly refusals and a network outage,
   not the absence of a copy: running `mme-eval reference` again tries them again). Putting institutionally
   obtained PDFs into `Evaluation/reference/papers/` widens the sample.

Only recall is measured here: a curated database lists one or a few values per material, so a value it lacks
is not an error. Precision is measured on hand-annotated papers (§ 2).

## 2 · Precision and recall on annotated papers

`mme-eval sheet` draws papers at random from the databases; a person annotates every value (correct /
partly / wrong) and every value missed; `mme-eval score` gives precision, recall and F1 with 95 % bootstrap
intervals, by property and field by field, and `mme-eval agree` the agreement of two annotators (Cohen's κ). **These numbers
depend on the annotation and are not in this document**: report them from `Evaluation/scores/report.md`.

### A first measurement of precision (activation energies, November 2026)

**Method.**
- **Who and how:** one person (an independent audit), judging each value from its stored sentence, and from the
  PDF when the sentence did not decide.
- **Which papers:** legal web papers that had not been used to write or check the rules.
- **Which values:** every activation energy the ranking would use (in range, not flagged) of 40 random papers,
  done twice on two different sets of 40 papers (rounds F and G).
- **When correct:** a value is fully correct when all five of these are right:
  - the number;
  - the material (a doped sample stored under its parent formula is wrong);
  - the origin, attribution and component;
  - the kind of energy;
  - that it is a candidate electrolyte.

| Round | Values | Fully correct | Correct if the doubtful cases are right |
|---|---:|---:|---:|
| F | 76 | 37 % (27–48 %) | 62 % (51–72 %) |
| G (after fixing what F showed) | 82 | 41 % (31–52 %) | 57 % (47–67 %) |

(95 % intervals.)

**What the numbers mean.**
- **The number itself** is read correctly almost always (95 % on an earlier round of 80 values).
- **Most errors are in what it is a value of:**
  - a doped sample stored under its parent formula ("Ga–LLZO" as Li7La3Zr2O12); far fewer since (see below);
  - a composite or polymer electrolyte stored as its ceramic or its salt;
  - another member of a composition series;
  - a value the sentence gives for something else.

  The rest are the measured/computed label, the mobile ion, or the kind of energy (local NMR hops vs long-range
  transport).
- **The weak link is paragraph context:** values whose material comes from the paragraph rather than the value's
  own sentence (`material_link` = `paragraph_topic`, `previous_sentence`) are the least reliable.
- **No simple filter of the columns reached 90 %** on both rounds.

**The material alone, in the text of a paper (2026-12-29).** Each value compared once with its sentence while the rules
were being written, without the whole paper and without a second judge: an indication, not an annotation. 408 papers on
garnets and NASICONs whose PDF was at hand:

| What was read | Result |
|---|---|
| 68 values drawn at random from papers not used to write the rules, two of a paper at the most | 25 of 34 conductivities and 22 to 26 of 34 activation energies had the right material: about three in four |
| The values that the rules of `bystanders.py` leave without a material (63 of 589 conductivities, 29 of 442 energies) | 88 of 92 had a wrong one, 2 had the right one, 2 can be read both ways |
| The values that the rules of `dopants.py` take from the parent compound, in a database of 29,723 papers read again from its sentences (741 of 40,568: 559 to the doped sample, 182 without a material); 60 of them drawn at random | 46 are right now; 11 had a wrong material and still have one, mostly because the parent itself was wrong; 3 are doubtful |
| The values whose sentence speaks of doping and that these rules leave where they are; 40 drawn at random | 2 are still a doped sample under its parent |
| 60 activation energies that a ranking would use, one a paper, drawn at random from the same database after the rules on doped samples | 35 right, 17 wrong, 8 doubtful. The material is wrong in 10 of the 17; the others are the moving ion, a cited value taken for the paper's own, or the energy of something else |
| The values that the rules written after that take from a material their sentence only names in passing, in the same database (of the values a ranking would use: 305 left without a material, 54 given to another compound and 2 to a doped sample); 52 drawn at random, none from the papers of those 60 energies | of 30 left without a material, 26 had a wrong one and 2 the right one; of 22 moved, 16 are right now and 6 were wrong and still are |

The rules of `bystanders.py` help where one paper names many materials — reviews, composites with a polymer, tables run into the text —
and little elsewhere. The first line of the table was measured before the rules on doped samples, and not again since.
Of the 17 wrong energies of the 60, reading the database again corrects, flags, marks as cited or takes the material from 14, and
leaves 3; the rules were written from these 17, so this says nothing of other papers, and the share of right values has not been measured again since.
A doped sample still goes to its parent when only the rest of the paper says that it is doped, or in a table whose rows do
not name it. `material_link` = `proximity` does not mean "the nearest name in the text": it is the only material the value's
own sentence names, or the one named since the value before it.

**What to do about it.** The values of a publication should be checked by a person; `mme-eval sheet` makes the
workbook for that. The judgements behind this table are not kept in this repository: treat the figures as an
indication until an annotation replaces them.

## 3 · What is read, and what is not

- **Properties.** Activation energies, ionic and electronic conductivities and diffusion coefficients are
  the quantities the rules are built for (activation energies and ionic conductivities are ranked); other
  properties (`properties.csv`) are extracted on a best-effort basis. The evaluation workbook lists them too, but
  no precision has been measured for them.
- **Units.** Energies in eV, meV, kJ/mol, kcal/mol; conductivities in S/cm, mS/cm, µS/cm, nS/cm, the same
  per metre, and inverse ohms (Ω⁻¹ cm⁻¹, mho/cm); a resistivity in Ω cm or kΩ cm when it is called ionic, electronic, bulk,
  total, grain-boundary or of the electrolyte (its inverse is kept); diffusion coefficients in cm²/s and m²/s, and
  in mm²/s, µm²/s, nm²/s, nm²/ns or Å²/ps (…) when the sentence names them so and speaks of no heat, viscosity or water.
  The error in brackets of "0.34(5) eV" is passed over, and "10−3.4 S/cm" is read as a power.
  Not read: a logarithm ("log σ = −3.4"), a product σT (S K cm⁻¹), an activation energy in kelvins or joules, S/dm, and
  a value with its unit only in a figure axis.
- **Composition series.** "Li6+xP1-xGexS5I", and mixtures such as "xLi2S–(100−x)P2S5" or
  "(100−x)(0.75Li2S·0.25P2S5)·xLiBH4", are resolved to one compound when the sentence (or the one before
  it) fixes x, when the paper's own label of the series comes with x, when a sentence pairs several values
  with several x, in a table with a column of x values, and when a sentence fixes x pages after the paper
  named the series, if the paper named only one series that this x fits. Otherwise the series is kept as
  written and never cut down to a compound it is not.
- **Tables.** Tables drawn with ruling lines, and those printed without (most journals'), found under their
  "Table N" caption by the alignment of their columns; a header on two lines ("σbulk" over "(S cm⁻¹)") and a
  unit in brackets, square brackets or after a slash are read, and so are a power of ten in the header
  ("σ (×10⁻⁴ S cm⁻¹)") and a logarithm ("−log σ (S cm⁻¹)"), given back as a conductivity. A cell with two numbers in it gives no value, since nothing says which one it is. A row gets its material from a column of
  formulas or, in a table of a series, from its value of x. Rows of a series whose formula cannot be worked
  out ("LATP-xSn"), and the rows of a table of fillers or additives, are not given a material. A table that
  loses its layout in the PDF (rows merged into one cell) is not read, and a table printed as an image
  is not read at all.
- **The material of a value.** A value is tied to the material its sentence names, or to the one the
  sentences before name. When the sentence names other materials too, the nearest formula wins: in
  "the sample with x = 50 exhibits 1.8 mS cm⁻¹ … than the 75Li2S·25P2S5 glass and the LiBH4 crystal" the
  value goes to LiBH4. A material named in a role that is never the sample takes no value — an example of a
  class ("halides such as Li3YCl6"), an electrode of
  a battery ("NCA//Li", "a LiFePO4 full cell"), a reagent ("NaH2PO4 as a phosphate source"), a filler, the
  salt of a polymer electrolyte, a group of a longer name ("TpPa-SO3Li"); such a value is kept without a
  material (`unassigned_values.csv`), and so is that of a composite of a ceramic with a polymer. A doped sample a paper names after its parent ("Ta-LLZO", "the
  Ta-doped LLZO", "Al-substituted Li7La3Zr2O12", "LLZO doped with Al", "… through Al doping") is a material of its own, `Ta-doped Li7La3Zr2O12`, ranked
  apart from the parent; it carries the parent's composition, since the dopant's amount is not in its name. A
  value of a doped sample whose sentence does not say doped with what is kept without a material; one whose sentence speaks
  of doping in a way the rules do not settle is flagged (`needs_check`: doped sample). The
  worked example (`resources/examples/`) shows the first case.
- **Transport component.** Bulk / grain boundary / total / surface is taken from the paper's words and from
  table headers (Ea,bulk, σ gb, σ tot); without them it is assumed (total for a conductivity) and the basis
  column says so. Filter on `n_assumed` before drawing conclusions from a component.
- **Scanned PDFs** are read with OCR (Tesseract), with the usual OCR errors; a PDF with no readable page
  (an incomplete download) is reported as failed, not entered empty.
- **Language.** English papers only.

## 4 · Where the papers come from

The web part downloads only legal copies: open-access copies, and the full texts of Elsevier and Wiley
through their text-and-data-mining APIs when the user's institution subscribes (on its network, or with
Elsevier's institutional token). A PDF put into a papers folder by hand has no record of its source; it is
extracted, but by default it is not drawn for the evaluation unless it is one of the user's own (part 1), and
neither is any paper the log of an earlier downloader records as coming from a shadow library. A curated benchmark therefore covers only the papers with an open copy.

## 5 · Confidence and the values to check

The `confidence` column is a heuristic score, not a calibrated probability. On 60 values read by hand
(2026-11-09) it separated right from wrong values only weakly (mean 0.66 for right values, 0.56 for wrong
ones). The `plausibility` column flags values outside the range usual for ion conductors, or carried by
electrons rather than an ion. The `needs_check` column says "yes", with the reasons, for a value worth a
look: out of range, unusual formula, doped sample, material from another sentence, table text, low
confidence. On those 60 values it flagged 4 of 12 wrong ones and 11 of 39 right ones; on the web database,
about a third of the values. It points at the values most worth checking, not a verdict: no value is
removed for a flag, and an unflagged value can be wrong.

**The limits are conventions of this program**, chosen to catch misreadings; no paper sets them. What they rest on:

| Limit | Why there | What it can flag wrongly |
|---|---|---|
| Activation energy 0.05–1.5 eV | Twice the thermal energy at room temperature (0.026 eV), and a barrier that leaves no measurable conduction there | An insulator studied hot (above 1.5 eV) |
| Ionic conductivity up to 0.1 S/cm | Three times the 0.032 S/cm of Na2.88Sb0.88W0.12S4, called the highest at room temperature in 2019 ([Hayashi et al.](https://doi.org/10.1038/s41467-019-13178-2)) | The best Ag+ and Cu+ conductors |
| … up to 10 S/cm when 100 °C or more is stated | Nernst-Einstein gives 6.5 S/cm at 300 °C for 2 × 10²² ions per cm³ moving as fast as in a liquid (10⁻⁴ cm²/s) | — |
| Ionic conductivity from 1e-12 S/cm, electronic 1e-14–1e4 S/cm, diffusion 1e-16–1e-3 cm²/s | Wide on purpose: about what a laboratory measures, up to a good electronic conductor and beyond a liquid | Values computed or extrapolated to low temperature |

**What the prefactor check finds** (`python -m mme.extraction.physics`). An activation energy and the conductivity near
room temperature of the same material, paper and component give a prefactor. Measured on 2026-12-29 on a database of
29,723 papers on garnets and NASICONs, for the 1,368 measured energies that have such a conductivity, with errors put in
on purpose:

| The pair | Outside 10^2–10^7 ("unusual" or worse) | Outside 10^0–10^10 ("disagrees") |
|---|---:|---:|
| As extracted | 25 % | 9 % |
| The energy of another paper | 37 % | 15 % |
| The conductivity 1,000 times too high (a unit misread) | 59 % | 14 % |
| The conductivity 1,000 times too low | 61 % | 23 % |
| The energy doubled | 79 % | 50 % |
| The energy halved | 54 % | 11 % |

So the check finds numbers and units misread, not materials mixed up: most energies of another paper pass, because ion
conductors resemble each other. "Agrees" is no proof that a value is right. The median prefactor of the pairs, 10^4.5
S·K/cm, is the one the theory gives (10^4.4). Of the 8,667 energies of the papers' own, 1,655 could be judged.

The classes of the ranking (`criteria*.toml`: below 0.25 eV, above 1 mS/cm, …) are conventions too. A study that uses
them says so, or sets its own in a copy of the file (`--criteria`).

## 6 · Platforms

Used daily on macOS (Python 3.13). On Ubuntu (Python 3.11 to 3.15), Windows and macOS (Python 3.15), the whole test suite,
windows included, runs at each change (continuous integration). The windows need Tk; on Linux, `python3-tk`.

Not tried by hand: other Linux distributions, and Windows screens scaled above 100 %. There the text is drawn by Windows at the size of the screen
(Windows 10 version 1809 and later); on an earlier Windows it may be a little blurred.
