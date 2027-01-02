# mme/extraction/bystanders.py
"""A material named beside a value is not always the one the value was measured on.

Most sentences that give a conductivity name one material, and it is that one's. In 70 papers of a real database,
compared with their sentences (2026-12-29), one such conductivity in three was of something else, nearly always in one of these ways:

    a composite with a polymer      "LLZO nanowires in PAN/LiClO4 reached 1.31 × 10−4 S/cm": of the composite
    a class of materials            "Oxides show up to 1 mS/cm, but react with cathodes (e.g., Na3V2(PO4)3)"
    a table run into the text       a line of cells: what stands beside a number there is chance
    the other side of a "vs."       "Li3OCl was far inferior to the LGPS family (0.85 vs. 10 mS/cm)"
    the sample once changed         "doping Li2Ta2SiO8 lowers the barrier from 0.56 to 0.35 eV": 0.35 is the doped one's
    what is absent, or a trace      "the argyrodite without residual LiBr", "GeS2 impurities"
    what it resembles               "drawing inspiration from Li10GeP2S12, a new analogue, Na11Sn2PS12, ..."
    examples of a class             "halides of up to 10 mS/cm, such as Li3YCl6, Li3InCl6 and Li2ZrCl6"
    a liquid electrolyte            "1 M LiPF6 in EC/DMC exhibits 10 mS/cm", "2 M ZnSO4": of the liquid (liquids.py)
    a salt, an interface, the parts of a solid solution

`of_none` says why a value is of no material its sentence names; `bystanders` which of them it cannot be of. A value
left without a material is kept, in unassigned_values.csv: no material is better than a wrong one."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import liquids
from .config import NO_FORMULA
from .context import comparison_clauses

Span = Tuple[int, int]
ONCE_CHANGED, WITH_POLYMER, TABLE_TEXT = "the sample once changed", "a composite with a polymer", "a table run into the text"
LIQUID = "a liquid electrolyte"

_POLYMER = re.compile(
    r'\b(?:PEO|PAN|PVDF|PMMA|PPC|PEG|PEGDA|PEGDME|PVA|PVP|PVC|PCL|PVB|PDMS|PTMC|PDOL|PETEA|CPEs?|SPEs?|GPEs?|HSEs?(?!\s+(?:functional|level|calc)))(?![A-Za-z\d])'
    r'|(?i:\bpoly\((?!cryst)|\bpoly(?:ethylene|vinylidene|acrylonitrile|propylene|carbonate|mer(?:s|ic)?|urethane|ether|ester)\w*'
    r'|\b(?:chitosan|cellulose|pectin|gelatin|starch|elastomer|ionic\s+liquids?)\b'
    r'|\bfillers?\b|\b(?:composite|hybrid|quasi-?solid(?:-state)?|gel)\s+(?:\w+\s+){0,2}(?:electrolytes?|membranes?|films?)\b)')
_CLASS = (r'(?:oxides?|sul(?:f|ph)ides?|halides?|chlorides?|phosphates?|borates?|hydrides?|borohydrides?|garnets?|'
          r'perovskites?|argyrodites?|polymers?|ceramics?|glasses)')
# "compared with sulfide, halide and polymer SSEs, LLZO ...": one of the classes, not a part of the sample.
_POLYMERS_AS_A_CLASS = re.compile(
    r'(?i)\b(?:(?:oxides?|sul(?:f|ph)?i?des?|halides?|chlorides?|phosphates?|hydrides?|borohydrides?|garnets?|perovskites?|nitrides?|inorganic|'
    r'liquid)(?:-based|-type)?\s*(?:,\s*(?:and\s+|or\s+)?|\s(?:and|or)\s+))+(?:solid\s+)?polymer(?:s|ic)?(?![a-z])'
    r'|\bpolymer(?:s|ic)?(?:-based)?\s*(?:,\s*(?:and\s+|or\s+)?|\s(?:and|or)\s+)(?=(?:oxide|sul(?:f|ph)ide|halide|hydride|garnet)s?\b)')
_HALIDE = re.compile(r'(?i)\b(?:halide|chloride|bromide|iodide)s?\b')  # whose solid electrolytes are "HSEs" too
# Where the sentence ends that the splitter ran into the next one: "... at 200 °C. To reduce ..."
_ENDS = re.compile(r'(?:[°◦º]\s?C|\d\s?K|\bRT|%|cm\s?[−–-]\s?[12])\s?\.\s+(?=[A-Z])')
_CLASS_SUBJECT = re.compile(
    rf'(?i)(?:^|[,;:(]\s*|\b(?:the|and|while|whereas|although|though|as|that|because|since|for\s+example,?|most|many|some)\s+)'
    rf'(?:(?!(?:this|these|those|such|our|both|the)\b)[\w-]+\s+)?{_CLASS}(?:[\s-]+(?:based|type))?'
    r'(?:\s+(?:solid(?:-state)?|superionic|electrolytes?|conductors?|SSEs?|SEs?|ISEs?|SICs?|materials?|compounds?|systems?|families|family))*'
    r'(?:\s*\([^()]{1,20}\))?\s+(?:\w+ly\s+|also\s+|can\s+|often\s+|usually\s+)*'
    r'(?:show|exhibit|demonstrate|ha[sv]e?|possess|deliver|achieve|display|reach|offer|provide|feature|present|attain)(?:e?s)?\b')
_THE_ONE = re.compile(r'(?i)\bthe\s+(?:oxide|sul(?:f|ph)ide|halide|chloride|phosphate|borate|hydride|borohydride|garnet|perovskite|argyrodite|ceramic|glass)'
                      r'\s+(?:\w+ly\s+|also\s+)?(?:shows|exhibits|demonstrates|has|possesses|delivers|achieves|displays|reaches|offers|provides|presents|attains)\b')
_EXAMPLES = re.compile(r'(?i)(?:\bsuch\s+as|\be\.\s?g\.,?|\bfor\s+example,?|\bfor\s+instance,?|\bincluding|(?<![-–])\blike)\s*:?\s*$')
_VERSUS = re.compile(r'(?i)\b(?:vs\.?|versus|(?:as\s+)?(?:compared|opposed)\s+(?:to|with))(?![a-z])')
# ... of one material, obtained in two ways: "larger than that of the CI-NEB result (0.52 vs. 0.45 eV)".
_METHODS = re.compile(r'\b(?:NEB|CI-NEB|AIMD|MD|MLMD|DFT|BVSE|BVEL|NMR|EIS|QENS|NNPs?|MLIPs?)\b'
                      r'|(?i:\b(?:experiment\w*|simulat\w+|calculat\w+|comput\w+|theor\w+|predict\w+|measured)\b)')
# What makes another composition of a sample (annealing or pressing it does not).
_CHANGED = re.compile(r'(?i)\b(?:doping|(?:co-?)?doped|dopants?|substitut\w+|introduc\w+|incorporat\w+|adding|addition|added|replac\w+|'
                      r'inserting|insertion|vacanc\w+|alloying)\b')
_FROM_TO = re.compile(r'(?i)^[^.;]{0,30}?\bto\s+(?:only\s+|just\s+|about\s+|around\s+|as\s+(?:low|high)\s+as\s+|[~≈∼]\s*)*$')
_CHANGES = re.compile(r'(?i)\b(?:lower|reduc|decreas|increas|enhanc|improv|rais|boost|drop|ris|chang|promot)\w*\b')
_SOLID_SOLUTION = re.compile(r'(?i)\b(?:solid\s+solutions?|mixtures?|composites?|heterostructures?)\s+(?:of|between)\s+(?:the\s+)?$')
_INTERFACE = re.compile(r'(?i)\binterfac\w+|\bheterostructur\w+|\bheterojunction\w*')
_ELECTRODE_EXAMPLE = re.compile(
    r'(?i)\b(?:cathodes?|anodes?|electrodes?)(?:\s+(?:active\s+)?materials?)?\s*(?:,|\()?\s*(?:such\s+as|e\.\s?g\.,?|like|including|i\.\s?e\.,?|of)?\s*$')
_PER_MASS_OF = re.compile(r'(?<![A-Za-z])[mk]?[AW]\s?h\s?(?:/\s?k?g|k?g\s?[−–-]\s?1)\s*(?:of\s+)?$')
# Two sentences the splitter left as one: "... from 50 to 150 C. Unlike garnets, no Li2CO3 forms".
_NEXT_SENTENCE = re.compile(r'(?<!\bal)(?<!\bFig)(?<!\bFigs)(?<!\bRef)(?<!\bRefs)(?<!\bEq)(?<!\bca)(?<!\bvs)(?<!\bapprox)[\w)\]]\.\s+[A-Z][a-z]{2,}\s')
# "without residual LiBr", "with and without CuO", "no H2S evolution", "unreacted LiBH4"
_ABSENT = re.compile(r'(?i)\b(?:(?:without|free\s+of|absence\s+of|lack\s+of|no)\s+(?:any\s+|the\s+|an?\s+|(?:residual|extra|additional|secondary|added|'
                     r'visible|obvious|detectable|unreacted|crystalline)\s+){0,2}|(?:residual|unreacted|remnants?\s+of|residues?\s+of)\s+)$')
# "impurity phases such as LiI", "ZrO2 impurities", "the Na3PO4 secondary phase"
_IMPURITY = r'(?:impurit(?:y|ies)|by-?products?|(?:secondary|second|impurity|minor|precipitation)\s+phases?|precipitates?)'
_IMPURITY_BEFORE = re.compile(rf'(?i)\b{_IMPURITY}\s*(?:\(|,)?\s*(?:such\s+as|like|of|including|e\.\s?g\.,?|i\.\s?e\.,?)?\s*$')
_IMPURITY_AFTER = re.compile(rf'(?i)[\s-]*{_IMPURITY}(?![a-z])')
_OF_ITS_OWN = re.compile(r'(?i)[^.;]{0,40}?,?\s*\b(?:which|that|whose|with|having)\b')  # "Na3PO4 precipitates, which have 10−6 S/cm"
_LIKENED = re.compile(r'(?i)\b(?:inspir\w+\s+(?:by|from)|analogous\s+to|analogues?\s+(?:of|to)|isostructural\s+(?:with|to)|isotypic\s+(?:with|to)|'
                      r'reminiscent\s+of|akin\s+to)\s+(?:the\s+|that\s+of\s+)?(?:(?!(?:and|but|with|in)\b|conductivit|energ|barrier|value)[\w-]+\s+){0,5}$')
# "Mg0.5Zr2(PO4)3 with β-Fe2(SO4)3 structure": what gives its name to a structure.
# (Not "in the Na2ZrCl6 structure, the barrier is 0.497 eV": that is Na2ZrCl6's.)
_WITH = re.compile(r'(?i)\b(?:with|adopts?|has|have|crystalli[sz]\w*\s+(?:in|with))\s+(?:the\s+|an?\s+)?(?:[αβγδ][-–]\s?)?$')
_STRUCTURE = re.compile(r'(?i)[\s-]*(?:type\s+|like\s+)?(?:crystal\s+)?structure\b')
# "(Li6PS5Cl, Ea = 0.21 eV; Li6.25PS4O1.25Cl0.75, Ea = 0.27 eV)": after the ";" a material has its own value.
_ITS_OWN = re.compile(r'\s*[,:(]\s*(?:E\s?a|σ)\w*\s*[=≈~]')
# "0.38 eV, 0.42 eV and 0.28 eV for A, B and C, respectively" of which A alone can be read: only the first is its.
_LABEL = r'[A-Z][A-Za-z\d.,()+−–-]*[A-Za-z\d)]'
_FIRST_OF_A_LIST = re.compile(rf'\s*(?:,\s*(?:and\s+)?|and\s+){_LABEL}[^;]{{0,120}}?,?\s*respectively\b')
_NEXT_OF_A_LIST = re.compile(r'\d\s*(?:m?eV|m?S\s?(?:/\s?cm|cm\s?[−–-]\s?1))?\s*(?:,\s*(?:and\s+)?|and\s+)[~≈∼]?\s*$')
_AND = re.compile(r'(?i)\s*(?:,\s*(?:and\s+|or\s+)?|and\s+|or\s+|&\s*)(?:the\s+)?')
_NUMBER_ALONE = re.compile(r'(?<![A-Za-z\d.])\d+(?:\.\d+)?(?![A-Za-z\d])')
_WORD = re.compile(r'[A-Za-z]{4,}')
# A number that says its unit or its power of ten is a value in a sentence: "3.1 · 10−7 S · cm−1 (0.67 eV)".
_WITH_UNIT = re.compile(r'\d+(?:\.\d+)?\s?(?:[·×x∙]\s?10\s?[−–-]?\s?\d+\s?)?(?:m?S\b|m?eV\b|kJ\b|K\b|[°◦º]\s?C\b|%|[nμµm]m\b|h\b|[MG]Pa\b|V\b'
                        r'|[·×x∙]\s?10)|10\s?[−–-]\s?\d+|cm\s?[−–-]\s?\d')
_CELLS = 8  # numbers of their own in a "sentence" that has fewer words than that: the cells of a table

_AGREES = re.compile(r'(?i)(?:agree|consistent|match)')
_FOR_ANOTHER = re.compile(r'\b(?:in|for|of)\s+(?:the\s+)?[A-Z]')  # "(0.04 eV in NLC vs. 0.26 eV in NLZC)": each says its own

_SOLID = re.compile(r'(?i)\s*(?:pellets?|powders?|(?:single\s+)?crystals?|solids?|ceramics?|itself)\b')
# The salts of liquid and polymer electrolytes: a conductivity named beside one is that of its solution.
SALTS = {"LiPF6", "LiClO4", "LiBF4", "LiAsF6", "NaPF6", "NaClO4", "NaBF4", "KPF6", "LiCSO3F3", "NaCSO3F3", "KCSO3F3"}
# "NaClO4/PC (2.2 × 10−3 S/cm)", "1 M NaClO4 EC:PC (8 mS/cm)"
_OF_THE_SOLUTION = re.compile(r'[^.;()]{0,25}\(\s*(?:σ\w*\s*[=≈~]\s*)?[~≈∼]?\s*')
_VESSEL = re.compile(r'(?i)\s*(?:crucibles?|boats?|(?:milling\s+)?(?:balls|jars?|media))\b')


def is_table_text(sent: str) -> bool:
    """Whether a "sentence" is the cells of a table that the PDF runs into the text."""
    numbers = len(_NUMBER_ALONE.findall(_WITH_UNIT.sub(" ", sent)))
    return numbers >= _CELLS and len(_WORD.findall(sent)) < numbers


def _clause(sent: str, span: Span, turns: Sequence[Span], compared: Sequence[Span]) -> Span:
    """The part of a sentence that speaks of a value: up to the "but" or "whereas" on each side of it; the comparison
    it stands in, when it stands in one."""
    inside = next((c for c in compared if c[0] <= span[0] < c[1]), None)
    if inside:
        return inside
    return (max((end for _, end in turns if end <= span[0]), default=0),
            min((start for start, _ in turns if start >= span[1]), default=len(sent)))


def _with_polymer(text: str, value: int, mentions: Sequence[Dict[str, Any]]) -> bool:
    """Whether a clause, whose value ends at `value`, speaks of a polymer as a part of the sample."""
    end = _ENDS.search(text, value)
    text = _POLYMERS_AS_A_CLASS.sub(" ", text[:end.end()] if end else text)
    halide = _HALIDE.search(text) or any({"Cl", "Br", "I"} & set(m["elements"]) and not {"P", "S"} & set(m["elements"]) for m in mentions)
    return any(not (halide and found.group().startswith("HSE")) for found in _POLYMER.finditer(text))


def of_none(sent: str, mentions: List[Dict[str, Any]], span: Span, before: Optional[Span], turns: Sequence[Span],
            compared: Sequence[Span]) -> str:
    """Why a value (its number at `span`) is of no material its sentence names; "" when it can be of one. `before` is
    where the number of the same property before it stands, `turns` the "but"s and "whereas"es of the sentence,
    `compared` its comparisons."""
    if is_table_text(sent):
        return TABLE_TEXT
    start, end = _clause(sent, span, turns, compared)
    clause = list(sent[start:end])
    for a, b in compared:  # what the clause is compared with is another thing
        if not a <= span[0] < b:
            for k in range(max(a, start), min(b, end)):
                clause[k - start] = " "
    text = "".join(clause)
    if _with_polymer(text, max(0, span[1] - start), mentions):
        return WITH_POLYMER
    if any(m["formula"] in SALTS and not _SOLID.match(sent, m["end"]) and m["end"] <= span[0]
           and _OF_THE_SOLUTION.fullmatch(sent, m["end"], span[0]) for m in mentions):
        return "a solution of a salt"
    in_a_liquid = liquids.parts(sent, mentions)
    if liquids.subject(sent, span, [m for j, m in enumerate(mentions) if j not in in_a_liquid]):
        return LIQUID
    subject = None
    for subject in _CLASS_SUBJECT.finditer(text, 0, max(0, span[0] - start)):
        pass
    # "The LLZTO ceramic has ...", "..., and the ceramic has ...": of one sample, not of a class.
    if subject and (_THE_ONE.search(subject.group()) or any(
            start + subject.start() <= m["start"] < start + subject.end() and not _EXAMPLES.search(sent[:m["start"]]) for m in mentions)):
        subject = None
    if subject and not any(start + subject.end() <= m["start"] < span[0] for m in mentions):
        return "a class of materials"
    if before is not None and before[1] <= span[0]:
        between = sent[before[1]:span[0]]
        if _VERSUS.search(between) and not _METHODS.search(text) \
                and not any(before[1] <= m["start"] < end for m in mentions):
            return "the other side of a comparison"
        named = [m for m in mentions if start <= m["start"] < end]
        if _FROM_TO.search(between) and re.search(r'(?i)\bfrom\s+[^.;]{0,20}$', sent[:before[0]]) and _CHANGED.search(text) \
                and _CHANGES.search(text) and len({m["formula"] for m in named}) == 1 \
                and "doped" not in named[0]["formula"] and not named[0].get("series"):
            return ONCE_CHANGED
    return ""


def other_side(sent: str, mentions: List[Dict[str, Any]], before: Span, span: Span,
               compared: Sequence[Span]) -> Tuple[Optional[int], bool]:
    """(the mention the second number of a pair is of, whether the first is of it too). "Li2.65S0.35P0.65 shows a higher
    conductivity than Li2.67S0.33P0.67 (0.78 vs 0.11 mS/cm)": 0.11 is what the sentence compares with; "the model matches the
    measured value of NaTaCl6 (2.5 vs. 3.3)": both are of one compound. None unless it is the one material of the comparison
    before them."""
    between = sent[before[1]:span[0]]
    if not _VERSUS.search(between) or _FOR_ANOTHER.search(between) or any(before[1] <= m["start"] < span[0] for m in mentions):
        return None, False
    since = max((c[0] for c in compared if c[0] < before[0]), default=None)
    if since is None or re.search(r'[.;]\s', sent[since:before[0]]):
        return None, False
    named = [j for j, m in enumerate(mentions) if since <= m["start"] and m["end"] <= before[0]]
    return (named[0], bool(_AGREES.match(sent, since))) if len(named) == 1 else (None, False)


def _before(sent: str, mention: Dict[str, Any]) -> str:
    """The words before a mention: what the patterns that end at it look at, and no more. (The whole of a long text, for
    each mention and each value, took minutes.)"""
    return sent[max(0, mention["start"] - 400):mention["start"]]


def _in_passing(sent: str, mention: Dict[str, Any], span: Span) -> bool:
    """Whether a material is named as what a sample does not hold, holds a trace of, or resembles."""
    left = _before(sent, mention)
    if _ABSENT.search(left) or _LIKENED.search(left):
        return True
    after = _IMPURITY_AFTER.match(sent, mention["end"])
    end = after.end() if after else mention["end"]
    return bool(after or _IMPURITY_BEFORE.search(left)) and not (span[0] >= end and _OF_ITS_OWN.match(sent[end:span[0]]))


def bystanders(sent: str, mentions: List[Dict[str, Any]], span: Span) -> Set[int]:
    """The mentions (by index) a value at `span` cannot be of, whatever their distance to it."""
    found: Set[int] = liquids.parts(sent, mentions)  # the ZnSO4 of "2 M ZnSO4"
    if any(m.get("in_words") for m in mentions):  # "... 1 mS/cm at 100 °C, close to that of liquids and the electrolyte β″-alumina"
        others = [(a, sent.find(")", a) if sent[:a].endswith("(") and ")" in sent[a:b] else b) for a, b in comparison_clauses(sent)]
        others = [(a, b) for a, b in others if not a <= span[0] < b]
        found |= {j for j, m in enumerate(mentions) if m.get("in_words") and any(a <= m["start"] < b for a, b in others)}
    examples = False
    for j, mention in enumerate(mentions):
        left = _before(sent, mention)
        between = sent[mentions[j - 1]["end"]:mention["start"]] if j else ""
        # "160 mAh g−1 LFP": the mass a capacity is given for.
        if _PER_MASS_OF.search(left) or (mention["start"] >= span[1] and _NEXT_SENTENCE.search(
                sent[span[1]:mention["start"]])):
            found.add(j)
        if _WITH.search(left) and _STRUCTURE.match(sent, mention["end"]):
            found.add(j)
        if _in_passing(sent, mention, span) or _VESSEL.match(sent, mention["end"]):
            found.add(j)
        if mention["start"] >= span[1] and ";" in sent[span[1]:mention["start"]] and _ITS_OWN.match(sent, mention["end"]):
            found.add(j)
        if len(mentions) == 1 and mention["start"] >= span[1] and _NEXT_OF_A_LIST.search(sent[:span[0]]) \
                and _FIRST_OF_A_LIST.match(sent, mention["end"]):
            found.add(j)
        if mention["formula"] in SALTS and not _SOLID.match(sent, mention["end"]):
            found.add(j)
        # "... of up to 10 mS/cm have been developed, such as A, B and C": none of them is said to reach it.
        if mention["start"] >= span[1]:
            examples = bool(_EXAMPLES.search(left)) or (examples and bool(_AND.fullmatch(between)))
            if examples or _ELECTRODE_EXAMPLE.search(left):
                found.add(j)
        follows = j and _AND.fullmatch(between)
        if follows and _VESSEL.match(sent, mention["end"]):
            found.add(j - 1)
        if follows and _SOLID_SOLUTION.search(sent[:mentions[j - 1]["start"]]):
            found.update((j - 1, j))
        if j and re.fullmatch(r'\s?[/|]\s?', between) and _INTERFACE.search(sent):
            found.update((j - 1, j))
    return found


def no_formula(sent: str, raw_value: str) -> str:
    """What stands for the material of a value without a formula: "no formula", and the liquid electrolyte it is of when its
    sentence names one ("no formula: 1 M LiPF6 in EC/DMC")."""
    at = sent.find(raw_value) if raw_value else -1
    liquid = liquids.name(sent, (at, at + len(raw_value))) if at >= 0 and not is_table_text(sent) else ""
    return f"{NO_FORMULA}: {liquid}" if liquid else NO_FORMULA
