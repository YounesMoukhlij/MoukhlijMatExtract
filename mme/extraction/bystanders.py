# mme/extraction/bystanders.py
"""A material named beside a value is not always the one the value was measured on.

Most sentences that give a conductivity name one material, and it is that one's. In 70 papers of a real database,
compared with their sentences (2026-12-29), one such conductivity in three was of something else, nearly always in one of these ways:

    a composite with a polymer      "LLZO nanowires in PAN/LiClO4 reached 1.31 × 10−4 S/cm": of the composite
    a class of materials            "Oxides show up to 1 mS/cm, but react with cathodes (e.g., Na3V2(PO4)3)"
    a table run into the text       a line of cells: what stands beside a number there is chance
    the other side of a "vs."       "Li3OCl was far inferior to the LGPS family (0.85 vs. 10 mS/cm)"
    the sample once changed         "doping Li2Ta2SiO8 lowers the barrier from 0.56 to 0.35 eV": 0.35 is the doped one's
    examples of a class             "halides of up to 10 mS/cm, such as Li3YCl6, Li3InCl6 and Li2ZrCl6"
    a salt, an interface, the parts of a solid solution

`of_none` says why a value is of no material its sentence names; `bystanders` which of them it cannot be of. A value
left without a material is kept, in unassigned_values.csv: no material is better than a wrong one."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

Span = Tuple[int, int]
ONCE_CHANGED = "the sample once changed"

_POLYMER = re.compile(
    r'\b(?:PEO|PAN|PVDF|PMMA|PPC|PEG|PEGDA|PEGDME|PVA|PVP|PVC|PCL|PVB|PDMS|PTMC|PDOL|PETEA|CPEs?|SPEs?|GPEs?|HSEs?(?!\s+(?:functional|level|calc)))(?![A-Za-z\d])'
    r'|(?i:\bpoly\((?!cryst)|\bpoly(?:ethylene|vinylidene|acrylonitrile|propylene|carbonate|mer(?:s|ic)?|urethane|ether|ester)\w*'
    r'|\b(?:chitosan|cellulose|pectin|gelatin|starch|elastomer|ionic\s+liquids?)\b'
    r'|\bfillers?\b|\b(?:composite|hybrid|quasi-?solid(?:-state)?|gel)\s+(?:\w+\s+){0,2}(?:electrolytes?|membranes?|films?)\b)')
_CLASS = (r'(?:oxides?|sul(?:f|ph)ides?|halides?|chlorides?|phosphates?|borates?|hydrides?|borohydrides?|garnets?|'
          r'perovskites?|argyrodites?|polymers?|ceramics?|glasses)')
_CLASS_SUBJECT = re.compile(
    rf'(?i)(?:^|[,;:(]\s*|\b(?:the|and|while|whereas|although|though|as|that|because|since|for\s+example,?|most|many|some)\s+)'
    rf'(?:(?!(?:this|these|those|such|our|both|the)\b)[\w-]+\s+)?{_CLASS}(?:[\s-]+(?:based|type))?'
    r'(?:\s+(?:solid(?:-state)?|superionic|electrolytes?|conductors?|SSEs?|SEs?|ISEs?|SICs?|materials?|compounds?|systems?|families|family))*'
    r'(?:\s*\([^()]{1,20}\))?\s+(?:\w+ly\s+|also\s+|can\s+|often\s+|usually\s+)*'
    r'(?:show|exhibit|demonstrate|ha[sv]e?|possess|deliver|achieve|display|reach|offer|provide|feature|present|attain)(?:e?s)?\b')
_EXAMPLES = re.compile(r'(?i)(?:\bsuch\s+as|\be\.\s?g\.,?|\bfor\s+example,?|\bfor\s+instance,?|\bincluding|\blike)\s*:?\s*$')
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
# "Mg0.5Zr2(PO4)3 with β-Fe2(SO4)3 structure": what gives its name to a structure.
_WITH = re.compile(r'(?i)\b(?:with|in|of|adopts?|has|have)\s+(?:the\s+|an?\s+)?(?:[αβγδ][-–]\s?)?$')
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

_SOLID = re.compile(r'(?i)\s*(?:pellets?|powders?|(?:single\s+)?crystals?|solids?|ceramics?|itself)\b')
# The salts of liquid and polymer electrolytes: a conductivity named beside one is that of its solution.
SALTS = {"LiPF6", "LiClO4", "LiBF4", "LiAsF6", "NaPF6", "NaClO4", "NaBF4", "KPF6"}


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


def of_none(sent: str, mentions: List[Dict[str, Any]], span: Span, before: Optional[Span], turns: Sequence[Span],
            compared: Sequence[Span]) -> str:
    """Why a value (its number at `span`) is of no material its sentence names; "" when it can be of one. `before` is
    where the number of the same property before it stands, `turns` the "but"s and "whereas"es of the sentence,
    `compared` its comparisons."""
    if is_table_text(sent):
        return "a table run into the text"
    start, end = _clause(sent, span, turns, compared)
    clause = list(sent[start:end])
    for a, b in compared:  # what the clause is compared with is another thing
        if not a <= span[0] < b:
            for k in range(max(a, start), min(b, end)):
                clause[k - start] = " "
    text = "".join(clause)
    if _POLYMER.search(text):
        return "a composite with a polymer"
    subject = None
    for subject in _CLASS_SUBJECT.finditer(text, 0, max(0, span[0] - start)):
        pass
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


def bystanders(sent: str, mentions: List[Dict[str, Any]], span: Span) -> Set[int]:
    """The mentions (by index) a value at `span` cannot be of, whatever their distance to it."""
    found: Set[int] = set()
    examples = False
    for j, mention in enumerate(mentions):
        left = sent[:mention["start"]]
        between = sent[mentions[j - 1]["end"]:mention["start"]] if j else ""
        # "160 mAh g−1 LFP": the mass a capacity is given for.
        if _PER_MASS_OF.search(left) or (mention["start"] >= span[1] and _NEXT_SENTENCE.search(
                sent[span[1]:mention["start"]])):
            found.add(j)
        if _WITH.search(left) and _STRUCTURE.match(sent, mention["end"]):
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
        if follows and _SOLID_SOLUTION.search(sent[:mentions[j - 1]["start"]]):
            found.update((j - 1, j))
        if j and re.fullmatch(r'\s?[/|]\s?', between) and _INTERFACE.search(sent):
            found.update((j - 1, j))
    return found
