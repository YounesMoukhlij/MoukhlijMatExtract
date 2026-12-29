# mme/extraction/dopants.py
"""Which sample a value is of, when its sentence speaks of doping: the parent compound, or the doped one.

A paper seldom writes the composition of a doped sample next to its value. It names the parent and says, somewhere in
the sentence, what was put in it:

    before the name       "Sulfur-doped LATP", "Ta5+-doped cubic LLZO", "NbCl5-, TaCl5- and SnCl2-doped LPSI"
    after the name        "LLZO doped with Al3+", "LLZO with a Ga content of 0.142", "LATP with Nb2O5 doping"
    as what was done      "the conductivity of LLZO is improved to 1.46 mS/cm through Ga-doping"
    as a change           "Zr doping could increase the conductivity of LiCoO2 from 4.8 × 10−8 to 5.7 × 10−8 S/cm"
    in two lists          "0.209 and 0.283 eV for Cl– and F–-doped samples, respectively"

`named_before` reads the first form, which is a part of the sample's name (chemistry.find_materials). `sample_of` reads
the others, for one value: it answers with the dopants of its sample, or that the sample is doped and the sentence does
not say with what ("through aliovalent doping"), or that nothing speaks against the parent.

A value of a doped sample goes to a material of its own, "Ga-doped Li7La3Zr2O12"; when the dopant is not named, to no
material at all (unassigned_values.csv): under its parent it would be wrong."""

from __future__ import annotations

import re
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

Span = Tuple[int, int]

SYMBOLS = frozenset(
    "H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr "
    "Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt "
    "Au Hg Tl Pb Bi".split())
# The elements by their names, and the oxides whose name says which cation is put in ("yttria-doped CeO2").
_NAMES = {name: symbol for symbol, names in {
    "Li": "lithium", "Na": "sodium", "K": "potassium", "Mg": "magnesium magnesia", "Ca": "calcium calcia", "Sr": "strontium",
    "Ba": "barium", "Sc": "scandium scandia", "Y": "yttrium yttria", "La": "lanthanum", "Ce": "cerium ceria", "Pr": "praseodymium",
    "Nd": "neodymium", "Sm": "samarium samaria", "Eu": "europium", "Gd": "gadolinium gadolinia", "Tb": "terbium",
    "Dy": "dysprosium", "Ho": "holmium", "Er": "erbium", "Tm": "thulium", "Yb": "ytterbium", "Lu": "lutetium",
    "Ti": "titanium titania", "Zr": "zirconium zirconia", "Hf": "hafnium", "V": "vanadium", "Nb": "niobium", "Ta": "tantalum",
    "Cr": "chromium", "Mo": "molybdenum", "W": "tungsten", "Mn": "manganese", "Fe": "iron", "Co": "cobalt", "Ni": "nickel",
    "Cu": "copper", "Ag": "silver", "Zn": "zinc", "Al": "aluminum aluminium alumina", "Ga": "gallium", "In": "indium",
    "Ge": "germanium", "Sn": "tin", "Sb": "antimony", "Bi": "bismuth", "B": "boron", "C": "carbon", "Si": "silicon silica",
    "N": "nitrogen", "P": "phosphorus phosphorous", "As": "arsenic", "O": "oxygen", "S": "sulfur sulphur", "Se": "selenium selenide",
    "Te": "tellurium", "F": "fluorine fluoride", "Cl": "chlorine chloride", "Br": "bromine bromide", "I": "iodine iodide",
    "H": "hydrogen"}.items() for name in names.split()}
_OXIDES = {"silica", "alumina", "titania", "zirconia", "ceria", "magnesia"}  # "in mesoporous silica": a thing, not a dopant
_HALOGENS = frozenset(("F", "Cl", "Br", "I"))
_ANIONS = frozenset("O F Cl Br I S Se Te N H P C B".split())
_UNITS = {"S", "C", "K", "V", "N", "F", "H", "W"}  # a symbol that is a unit when it follows a number
# A symbol that is also a word: "In doped LLZO, the barrier …", "As doping goes on".
_ALSO_WORDS = {"In", "As", "At", "I", "Be", "He", "No"}

_HYPHEN = r'[-‐‑─–−]'
_SEVERAL = r'(?:co|dual|double|tri|triple|ternary|multi)'
_CHARGE = rf'(?:\s?\d?\s?\+|\s?\d?\s?{_HYPHEN}(?=[\s/,)]|{_HYPHEN}|co[\s-]?dop))'
_ONE = (rf'(?:(?i:(?:{"|".join(sorted(_NAMES, key=len, reverse=True))}))(?![a-z])(?:\s?\([A-Z][a-z]?\))?'
        r'|(?:\(?[A-Z][a-z]?\)?\d*(?:\.\d+)?){2,5}(?![A-Za-z])'
        rf'|[A-Z][a-z]?(?:{_CHARGE}|\s?\([IV]+\)|\d(?![\w.]))?(?:(?![A-Za-z\d])|(?=doped|doping)))')
_SEPARATOR = rf'(?:\s*{_HYPHEN}?\s*(?:,\s*(?:and\s+|or\s+)?|/|\+|&\s*|and\s+|or\s+)\s*|\s?{_HYPHEN}\s?)'
# "0.1 mol Rb, 0.2 mol Ga and 0.6 mol Nb"
_AND_THEN = rf'{_SEPARATOR}(?:\d*\.?\d+\s?(?:(?:mol|at)\.?\s?)?%?\s+(?:of\s+)?)?'
_LIST = rf'{_ONE}(?:{_SEPARATOR}{_ONE})*'
_ITEM = re.compile(_ONE)
# "Al element doping", "Mg/F dual-doped", "Nb aliovalent substitution".
_QUALIFIER = (r'(?:co|dual|double|tri|triple|ternary|multi|single|aliovalent|isovalent|supervalent|heterovalent|homovalent|element(?:al)?|only|'
              r'heteroatom|atoms?|ions?|cat(?:ion(?:ic)?)|an(?:ion(?:ic)?)|partial|light|slight|heavy|trace|appropriate|optimal|bulk)')
# What may stand between the dopants and the word: "Ta5+-doped", "Ga3+ as a dopant", "Dy and Gd were also doped into …".
_LIST_BEFORE = re.compile(rf'(?<![A-Za-z\d.°])({_LIST})((?:\s*{_HYPHEN})?\s*(?:{_QUALIFIER}(?:[\s-]+|(?=dop)))*|\s+as\s+(?:an?\s+|the\s+)?|'
                          r'\s+(?:is|was|are|were|(?:can|could|may)\s+be|ha(?:s|ve)\s+been)\s+(?:\w+ly\s+|also\s+)?)$')
# "doped with 5 mol% Al", "doped with a small amount of both Al and Ga"
_MEASURE = (r'(?:(?:both|either|only|trivalent|pentavalent|tetravalent|divalent|\d+(?:\.\d+)?\s?(?:(?:mol|at|wt|mass)\.?\s?)?%?|x\s*=\s*\d*\.?\d+|'
            r'an?\s+(?:small|certain|appropriate)\s+amount|(?:small|different|various)\s+amounts?|of|the)\s+){0,4}')
_LIST_AFTER = re.compile(rf'\s*(?:with|by|using)\s+{_MEASURE}({_ONE}(?:{_AND_THEN}{_ONE})*)')
_CO = re.compile(rf'(?i){_SEVERAL}[\s-]*$')
_TOGETHER = re.compile(rf'(?i){_SEVERAL}[\s-]?(?:dop|subst)')

# The words that say something was put into a compound …
_CUE = re.compile(rf'(?:(?<![A-Za-z])|(?<=[A-Z][a-z]))(?i:(?:{_SEVERAL}[\s-]?)?'
                  r'(doped|doping|dopants?|substitut(?:ed|ions?|ing)|incorporat(?:ed|ing|ion)|introduc(?:e[ds]?|ing|tion)|'
                  r'replac(?:ed|ing|ement)|contents?|concentrations?))(?![a-z])')
# … those that say so without naming what (a "content" or an "introduction" may be of anything) …
_SAYS_ALONE = re.compile(r'(?i)dop|substitut')
_ADDS_ONLY_ELEMENTS = re.compile(r'(?i)incorporat|introduc|content|concentration')  # "incorporating SiO2": a filler
_DONE_BY = re.compile(r'(?i)(?:introduc|incorporat|replac)(?:ed|es)\b')
_GROUP_BEFORE = re.compile(r'(?i)(?:yl|oxy|amino|fluoro|cyano)\s?[-‐‑–]\s?$')
_SWAPS = re.compile(r'(?i)substitut|replac')
# … and those that say it was not.
_UNDOPED = re.compile(
    r'(?i)\b(?:un|non)[\s-]?(?:[A-Z][a-z]?\d?\+?[\s-])?(?:doped|substituted|modified)\b'
    r'|\b(?:pristine|stoichiometric|pure|bare|parent|original|unsubstituted|dopant[\s-]free)\b'
    r'|(?-i:\b[A-Z][a-z]?-free\b)'
    r'|\b(?:without|before|prior\s+to|no|absence\s+of|instead\s+of|free\s+of)\s+(?:any\s+|the\s+|an?\s+)?(?:[\w+-]+\s+){0,2}?'
    r'(?:dop\w+|substitut\w+)')
# Words between "doped" and the name of the sample: "Al-doped cubic LLZO", "Ta-doped garnet-type LLZO", "Cl-doped t-Na3PS4".
_NOT_AN_ADJECTIVE = (r'(?:and|or|but|than|as|is|are|was|were|be|been|has|have|had|with|in|on|of|for|to|by|from|at|the|an?|that|which|'
                     r'while|whereas|when|where|into|via|vs|versus|over|not|un-?doped|pristine|pure|bare|samples?|pellets?|'
                     r'compounds?|materials?|systems?|compositions?|electrodes?|cathodes?|anodes?|carbon|graph\w+|\w+(?<![ou])s)\b')
_ADJECTIVES = (rf'(?:(?:(?!{_NOT_AN_ADJECTIVE})[a-z][\w-]*|(?:NASICON|LISICON|Garnet|Perovskite)[\w-]*)\s+){{0,3}}'
               r'(?:(?:[a-z]|[αβγδ]|HT|LT|BM|SS)[-–])?')
_ATTRIBUTE = re.compile(rf'((?:{_SEVERAL}[\s-]?)?(?:doped|substituted|stabili[sz]ed))[\s-]+{_ADJECTIVES}$')
_UNDOPED_NAME = re.compile(rf'(?i:\b(?:(?:un|non)[\s-]?(?:doped|substituted|modified)|pristine|pure|bare|parent|original|unsubstituted))'
                           rf'\s+{_ADJECTIVES}$')
# The things a "doped" is said of that are no sample of the compound the sentence names.
_ANOTHER_THING = re.compile(
    r'[\s-]+(?:\w+-?\w*\s+)?(?:carbons?|graph\w+|polymers?|biopolymers?|PEO|PAN|PVDF|MXenes?|ceria|zirconia|silic\w+|cathodes?|anodes?|'
    r'electrodes?|membranes?|coatings?|layers?|nanotubes?|interlayers?|interfaces?|catalysts?)\b')

# "from 0.56 to 0.35 eV": what it was before — but not in "ranging from 0.3 to 0.4 eV".
_NUMBER_FROM = re.compile(
    r'(?i)(?<!ranging )(?<!ranged )(?<!ranges )(?<!range )(?<!varying )(?<!varied )(?<!varies )(?<!vary )\bfrom\s+'
    r'(?:(?:the\s+original|an?\s+initial|about|around|approximately|only|ca\.|(?:E\s?a|σ\w*)(?=\s*[=~≈∼]))\s*|[=~≈∼]\s*)*$')
# "0.71 eV in pure Na3PO4", "0.5 eV (undoped)", "10−6 S/cm that is favoured in the pure system"
_FOR_IT = re.compile(r'(?i)^[\s)]*(?:(?:(?:that|which)\s+is\s+\w+\s+)?(?:for|in|of)\s+(?:the\s+|an?\s+)?|\()$')
_FOR_DOPED = re.compile(r'(?i)^[\s)]*(?:\([^()]{1,30}\)\s*)?(?:(?:is|was|were|are)\s+)?(?:\w+ed\s+)?(?:for|in|with)\s+(?:the\s+|an?\s+)?$')
# What may stand between a value and a doping it is the result of: "1.46 mS/cm (25 °C) through Ga-doping" — and what ends
# it: "2 mS/cm, which can be tuned by doping", "7 × 10−5 S/cm and its stability was improved by substituting …".
_RESULT_OF = re.compile(r'(?i)\b(?:by|through|via|with|when|upon|after|using|for|due\s+to|owing\s+to|because\s+of|thanks\s+to|'
                        r'following|employing|of|in)\s+(?:the\s+|an?\s+)?(?:[\w+,/-]+\s+){0,5}$')
_ANOTHER_STATEMENT = re.compile(
    r'(?i)[.;:]\s|\.\d[\d,–-]*\s+(?-i:[A-Z])|\b(?:effects?|influences?|stud(?:y|ied)|investigat\w+|origin|our|we|and|but|which|that|'
    r'while|whereas|however|can|could|may|might|has|have|had|was|were|is|are|requir\w+|need\w*|further|additional|therefore|thus|so|'
    r'verifying|indicating|suggesting|demonstrating|confirming|highlighting|revealing|proving|'
    r'researchers?|toward?s?|before|than|compared|unlike|similar|if)\b')
_IMPROVES = re.compile(r'(?i)\b(?:increas|improv|enhanc|rais|rose|boost|reduc|lower|decreas|drop|achiev|reach|yield|result|lead|led\b|'
                       r'exhibit|show|deliver|possess|obtain|demonstrat|stabili|provid|attain|realiz|optimi|promot|gave|giv)')
_BY = re.compile(r'(?i)\b(?:by|through|via|with|after|upon|when|using|employing|under)\s+(?:[\w-]+\s+){0,4}$')
_OF_ITSELF = re.compile(r'(?i)\b(?:inherent|intrinsic)\s+(?:\w+\s+)?(?:conductivit|propert|energ|barrier|value)')
_LEVEL = re.compile(r'(?i)\s+(?:levels?|contents?|amounts?|concentrations?|ratios?)\b')
_IN_IT = re.compile(r'(?i)\b(?:in|into|of|to|for|on)\s+(?:[\w-]+\s+){0,5}$')
# What the doping makes is written out: "… led to Na4Co7(AsO4)6", "to yield 1/2Na2CO3-NbCl5", "in compounds like …".
_MADE = re.compile(r'(?i)\b(?:to|yield\w*|form\w*|giv\w+|obtain\w*|prepar\w+|synthesi\w+|result\w*\s+in|namely|such\s+as|like|e\.\s?g\.|'
                   r'i\.\s?e\.|compositions?|formula|called|denoted)[\s,:(]+(?:[\w-]+\s+){0,3}$')
_SITE = re.compile(rf'\s*{_HYPHEN}?\s*(?:sites?|positions?|sublattices?|vacanc\w+|interstitials?|ions?\s+(?:conduct|transport|diffus|migrat)\w*)\b')
_PHRASE_END = re.compile(
    r'(?i)[.;:]\s|\(|,\s+(?:which|the|it|its|this|while|whereas|and\s+the)\b|\b(?:is|are|was|were|has|have|had|can|could|may|might|which|that|'
    r'results?|resulted|leads?|led|to|show\w*|exhibit\w*|achiev\w+|reach\w*|yield\w*|deliver\w*|possess\w*|gave|gives?|'
    r'(?:increas|decreas|improv|enhanc|reduc|lower|rais|boost)\w*)\b')
_BRACKETED = re.compile(rf'(?<![A-Za-z\d)])({_ONE})\s*\([^()]{{0,60}}$')
_INTO = re.compile(r'(?i)\b(?:with|by)\b')
_NAMES_IT = re.compile(r'(?i)\b(?:with|by|namely|such\s+as|i\.\s?e\.|e\.\s?g\.)')
_DOPED_INTO = re.compile(rf'\s+(?:(?:cations?|anions?|ions?|elements?)\s+)?{_LIST}\s+(?:(?:cations?|anions?|ions?)\s+)?'
                         r'(?:into|in|at|onto|on)\b')
_FOR = re.compile(r'(?i)\b(?:for|into|in|on|at)\b')
_ALTERNATIVES_BEFORE = re.compile(r'(?i)\b(?:such\s+as|e\.\s?g\.,?|like|including|either|various|different)\s*$')
_ALTERNATIVES_AFTER = re.compile(r'(?i)^\s*,?\s*(?:etc|and\s+so\s+on|and\s+others?|or\s)')

_JOINED = re.compile(r'\s*(?:,\s*(?:and\s+)?|and\s+|&\s*)\s*')
# What stands between the name of a doped sample and its formula.
_SPELLED = re.compile(r'\s*(?:(?:compositions?|samples?|ceramics?|pellets?)\s*)?(?:\(|,?\s*(?:that\s+is|i\.\s?e\.|viz\.|namely),?)?'
                      r'\s*(?:(?:i\.\s?e\.|viz\.|namely|with),?\s*)?')
PARENT, DOPED, UNNAMED, UNDOPED = "parent", "doped", "unnamed", "undoped"


class Sample(NamedTuple):
    """What a sentence says of the sample a value was measured on."""
    # PARENT: nothing speaks against the material named; DOPED: with `dopants`; UNNAMED: doped, and not said with what;
    # UNDOPED: the compound itself, though its name in the sentence says doped ("undoped, Al-doped and Ga-doped LLZO").
    state: str
    dopants: Tuple[str, ...] = ()


class _Named(NamedTuple):
    """The dopants a doping word names. `apart`: each is of a sample of its own ("Al- and Ta-doped"), not one sample's.
    `groups`: the samples when each has several ("Yb/Sc and Ce/Sc co-doping")."""
    dopants: Tuple[str, ...]
    apart: bool
    start: int
    groups: Tuple[Tuple[str, ...], ...] = ()


def _symbol(item: str, compounds: bool = True) -> str:
    """How a dopant is written in the name of its sample: "Ta" for "Ta5+" and "tantalum", "Nb2O5" as it is; "" for what is
    no element and no compound of elements."""
    name = _NAMES.get(re.sub(r'\s?\(.*', '', item).strip().lower())  # "tungsten (W)"
    if name:
        return name
    bare = re.sub(r'\s?\([IV]+\)$', '', item).strip()
    single = re.fullmatch(rf'([A-Z][a-z]?)\d?(?:\s?\d?\s?(?:\+|{_HYPHEN}))?', bare)
    if single:
        return single.group(1) if single.group(1) in SYMBOLS else ""
    parts = re.findall(r'[A-Z][a-z]?', bare)
    if bare == "".join(parts) and all(p in SYMBOLS for p in parts) and not set(parts) & _ANIONS and re.search('[a-z]', bare):
        return "-".join(parts)  # "BiGa-LLZO" holds Bi and Ga
    # "NP-doped" is as often nanoparticles as N and P: a compound has a subscript or a lower-case letter.
    if compounds and len(set(parts)) >= 2 and all(p in SYMBOLS for p in parts) and re.search(r'[a-z\d]', bare):
        return bare if bare.count('(') == bare.count(')') else bare.strip('()')  # "BASE (TiO2-doped)"
    return ""


def elements_of(dopant: str) -> List[str]:
    return re.findall(r'[A-Z][a-z]?', dopant)


def _items(text: str, compounds: bool = True) -> Optional[List[str]]:
    """The dopants of a list ("Mg, Al and Ta5+"), or None when one of its items is none."""
    items = [_symbol(m.group(), compounds) for m in _ITEM.finditer(text)]
    return list(dict.fromkeys(items)) if items and all(items) else None


def _read_before(text: str, word: str, compounds: bool = True) -> Optional[_Named]:
    """The dopants right before a doping word (`word`), which starts where `text` ends."""
    cut = max(0, len(text) - 100)
    m = _LIST_BEFORE.search(text, cut)
    if not m:
        return None
    joiner, start, items = m.group(2), m.end(1), []
    for item in reversed(list(_ITEM.finditer(text, m.start(1), m.end(1)))):  # "the Al-doped LLZO and Al ─N co-doped": from the end
        symbol = _symbol(item.group(), compounds)
        # "Compared with Li3InCl6, indium doping": a compound is in no list with an element, unless both are put in.
        if not symbol or (_is_unit(text, item.start(), item.end()) and not re.match(_HYPHEN, text[item.end():])) or (
                items and len(elements_of(symbol)) > 2 and len(elements_of(items[0])) == 1 and not _CO.search(joiner)):
            break
        items, start = [symbol, *items], item.start()
    if _DONE_BY.match(word) and not re.search(_HYPHEN, joiner):
        return None  # "In 2022, Li introduced SiW11 into Nafion": an author
    items, listed = list(dict.fromkeys(items)), text[start:m.end(1)]
    if not items or text[:start].lower().endswith(("group ", "non-", "non ")) or (len(items) == 1 and listed.strip() in _ALSO_WORDS and not re.search(_HYPHEN, joiner)):
        return None
    together = bool(_CO.search(joiner) or _TOGETHER.match(word))
    apart = len(items) > 1 and not together and bool(
        len(items) > 3 or re.search(rf'{_HYPHEN}\s*,|{_HYPHEN}\s+(?:and|or)\s|\bor\s', listed) or _ALTERNATIVES_BEFORE.search(text[:start]))
    parts = re.split(r'\s*(?:,\s*(?:and\s+|or\s+)?|\band\s+|\bor\s+)', listed) if "/" in listed else []
    groups = [tuple(_items(part, compounds) or ()) for part in parts] if len(parts) > 1 else []
    return _Named(tuple(items), apart or bool(groups), start, tuple(groups) if all(groups) else ())


def named_before(before: str) -> Optional[_Named]:
    """The dopants in the name of a sample whose parent starts where `before` ends: "Ta5+-doped cubic " (LLZO)."""
    word = _ATTRIBUTE.search(before)
    if not word:
        return None
    return _read_before(before[:word.start(1)], word.group(1))


def speaks_of_doping(sentence: str) -> bool:
    return bool(_CUE.search(sentence))


def is_undoped(before: str) -> bool:
    """Whether a name that starts where `before` ends is said to be the undoped compound's: "pristine LLZO"."""
    return bool(_UNDOPED_NAME.search(before))


def _is_unit(text: str, start: int, end: int) -> bool:
    """Whether a symbol is a unit after its number: the S of "10−3 S cm−1", the C of "80 ◦C"."""
    return text[start:end] in _UNITS and bool(re.search(r'(?:\d|[°◦º˚])\s?$', text[max(0, start - 4):start]))


def _free(start: int, end: int, taken: Sequence[Span]) -> bool:
    return not any(a < end and start < b for a, b in taken)


def _read_after(sent: str, cue: "re.Match", taken: Sequence[Span]) -> Optional[_Named]:
    """The dopants a doping word is followed by: "doped with Al", "doping Sr2+ into …", "substituting S with O"."""
    compounds = not _ADDS_ONLY_ELEMENTS.search(cue.group(1))
    right = _LIST_AFTER.match(sent, cue.end())
    if right and _free(right.start(1), right.end(1), taken) and not _SITE.match(sent, right.end(1)):
        items = _items(right.group(1), compounds)
        if items:
            together = bool(_TOGETHER.match(cue.group()))
            apart = len(items) > 1 and not together and bool(
                len(items) > 2 or re.search(r'\bor\s', right.group(1)) or re.search(r'(?i)\beither\s', sent[cue.end():right.start(1)])
                or _ALTERNATIVES_AFTER.match(sent[right.end(1):]))
            return _Named(tuple(items), apart, cue.start())
    if re.match(r'(?i)content|concentration', cue.group(1)):
        return None
    stop = _PHRASE_END.search(sent, cue.end())
    end = min(stop.start() if stop else len(sent), cue.end() + 90)
    found: List[Tuple[int, int, str]] = []
    begin = cue.end()
    if cue.group(1).lower() in ("doped", "substituted") and not _DOPED_INTO.match(sent, begin):
        # "the doped LiAlPON" is the sample; "doped LLZO with Al" names the dopant.
        begin = next((m.end() for m in _NAMES_IT.finditer(sent, begin, end)), end)
    for m in _ITEM.finditer(sent, begin, end):
        if m.start() and re.match(r'[\w.]', sent[m.start() - 1]) or not _free(m.start(), m.end(), taken) \
                or _SITE.match(sent, m.end()) or _is_unit(sent, m.start(), m.end()) \
                or (m.group() in _ALSO_WORDS and not (found and re.fullmatch(_AND_THEN, sent[found[-1][1]:m.start()]))):
            continue
        symbol = _symbol(m.group(), compounds)
        if symbol and m.group().lower() not in _OXIDES:
            found.append((m.start(), m.end(), symbol))
    if not found:
        return None
    if _SWAPS.search(cue.group(1)):  # "S with O" puts O in; so does "O for S"
        change = _INTO.search(sent, cue.end(), end)
        if change:
            found = [f for f in found if f[0] > change.start()]
        else:
            change = _FOR.search(sent, found[0][1], end)
            found = [f for f in found if not change or f[1] <= change.start()]
    # One list only: what is named after another word belongs to something else.
    first = [f for k, f in enumerate(found)
             if all(re.fullmatch(_AND_THEN, sent[a[1]:b[0]]) for a, b in zip(found[:k], found[1:k + 1]))]
    items = tuple(dict.fromkeys(f[2] for f in first))
    # "dual doping,[115] and Mo et al.": one name some way off is not what two dopants are
    if not items or (len(items) == 1 and _TOGETHER.match(cue.group()) and first[0][0] - cue.end() > 25):
        return None
    apart = len(items) > 1 and (len(items) > 2 or bool(re.search(r'\bor\s', sent[first[0][0]:first[-1][1]])))
    return _Named(items, apart and not _TOGETHER.match(cue.group()), cue.start())


def _missing(named: Sequence[str], amounts: Dict[str, Any]) -> List[str]:
    return [d for d in named if any(e not in amounts for e in elements_of(d))]


def _is_parent(amounts: Dict[str, Any]) -> bool:
    """Whether a composition is that of a parent compound: whole numbers only, and one halogen. Li6.5La3Zr1.5Ta0.5O12 is a
    doped one already, and Li3YBr3Cl3 a substituted one."""
    return len(_HALOGENS & set(amounts)) < 2 and all(isinstance(a, (int, float)) and abs(a - round(a)) < 1e-6 for a in amounts.values())


# ";", "… of LLZO. The", and with a citation run on: "structure.1−3 LLZO solid-state", "10−3 S cm−1.22−24 High-energy"
_NEXT_SENTENCE = re.compile(r';|(?<=[a-z\d)\]%+−–-])\.\s+(?=[A-Z][a-z])|(?:(?<=[A-Za-z)\]])|(?<=[−-]1))\.\d{1,3}(?:[,−–-]\d{1,3})*\s+(?=[A-Z][A-Za-z]{2})')


def _clause(sent: str, span: Span, turns: Sequence[Span], compared: Sequence[Span]) -> Span:
    """The part of the sentence that speaks of a value: the comparison it stands in, else up to a "but", a ";" or the next
    sentence on each side of it."""
    inside = next((c for c in compared if c[0] <= span[0] < c[1]), None)
    if inside:
        return inside
    breaks = [*turns, *(m.span() for m in _NEXT_SENTENCE.finditer(sent))]
    return (max((end for _, end in breaks if end <= span[0]), default=0),
            min((start for start, _ in breaks if start >= span[1]), default=len(sent)))


def sample_of(sent: str, parent: Dict[str, Any], mentions: Sequence[Dict[str, Any]], span: Span, siblings: Sequence[Span] = (),
              paired: bool = False, turns: Sequence[Span] = (), compared: Sequence[Span] = ()) -> Sample:
    """The sample a value (its number at `span`) is of, in a sentence that ties it to `parent`. `mentions` are the materials
    the sentence names, `siblings` the values of the same property in it (this one included), `paired` whether it pairs
    its lists off ("respectively"), `turns` its "but"s and "whereas"es, `compared` its comparisons."""
    sample = _sample_of(sent, parent, mentions, span, siblings, paired, turns, compared)
    # "Al- and Ta-doped LLZO" is no one sample: a value that is not told which of them it is of has none.
    return Sample(UNNAMED) if sample.state == PARENT and parent.get("apart") else sample


def _sample_of(sent: str, parent: Dict[str, Any], mentions: Sequence[Dict[str, Any]], span: Span, siblings: Sequence[Span],
               paired: bool, turns: Sequence[Span], compared: Sequence[Span]) -> Sample:
    amounts = parent.get("elements")
    if not isinstance(amounts, dict) or not amounts:
        return Sample(PARENT)
    start, end = _clause(sent, span, turns, compared)
    if parent.get("apart"):  # "Al- and Ta-doped LLZO show ... but lower energies of 0.28 and 0.29 eV, respectively"
        start = min(start, parent["start"])
    # A sample its name says doped is that one, unless the sentence goes on: "Cl-doped Na3PS4 reaches 1.1 mS/cm, while Br
    # doping gives 2.4 mS/cm".
    own = bool(parent.get("dopants")) and not parent.get("apart")
    host = [m for m in mentions if m["formula"] == parent["formula"]]
    others = [m for m in mentions if m["formula"] != parent["formula"] and m["formula"] != parent.get("parent")]
    # "(0.98 mS/cm vs. 0.14 mS/cm for pristine LZC)" is said in passing, for a value after the bracket.
    asides = [*compared, *(m.span() for m in re.finditer(r'\([^()]*(?:\([^()]*\)[^()]*)*\)', sent))]
    undoped = [m.span() for m in _UNDOPED.finditer(sent, start, end)
               if not any(a <= m.start() < b and not a <= span[0] < b for a, b in asides)]

    cues: List[Tuple["re.Match", Optional[_Named]]] = []
    for cue in _CUE.finditer(sent, start, end):
        if not _free(cue.start(), cue.end(), undoped) \
                or any(a <= cue.start() < b and not a <= span[0] < b for a, b in compared):
            continue
        rest = sent[cue.end():]
        # "N-doped carbon", "LiNO3-doped biopolymers": another thing altogether.
        if cue.group(1).lower() in ("doped", "substituted") and _ANOTHER_THING.match(rest):
            continue
        opened = sent.rfind("(", 0, cue.start()) if rest.startswith(")") else -1
        if opened >= 0 and not any(0 <= opened - m["end"] < 25 for m in host):  # "BASE (TiO2-doped) 300 mS/cm, BASE + YSZ …"
            continue
        # "Sn-doped Na3PS4", "doping of Ca in Na2Zn2TeO6": what was doped is the first material the phrase goes on to name.
        target = next((m for m in mentions if m["start"] >= cue.end() and not _is_dopant(sent, m, cue)), None)
        if target in others and target["start"] - cue.end() < 60 and not _PHRASE_END.search(sent, cue.end(), target["start"]):
            continue
        # Another material stands between the doping and the one it would be of.
        near = min(host, key=lambda m: abs(m["start"] - cue.start()), default=None)
        if near is not None:
            low, high = sorted((near["start"], cue.start()))
            if any(low < m["start"] < high and not _is_dopant(sent, m, cue) for m in others):
                continue
        compounds = not _ADDS_ONLY_ELEMENTS.search(cue.group(1))
        others_spans = [(m["start"], m["end"]) for m in mentions if not _is_dopant(sent, m, cue)]
        behind = _LIST_AFTER.match(sent, cue.end())
        named = _read_after(sent, cue, others_spans) if behind else None
        named = named or _read_before(sent[:cue.start()], cue.group(), compounds) or _read_after(sent, cue, others_spans)
        if named is None and (not _SAYS_ALONE.search(cue.group(1)) or _GROUP_BEFORE.search(sent, 0, cue.start())
                              or (cue.group(1).lower() == "substituting" and target in host and target["start"] - cue.end() < 30)):
            continue  # "ethyl-substituted" is chemistry of molecules; "substituting cold-pressed LPSCl with sintered LPSCl" no doping
        cues.append((cue, named))
    # "thanks to K+ doping, the barrier in K+-doped NVPF was reduced from 0.85 eV to 0.75 eV": what it was without
    if own and _NUMBER_FROM.search(sent[:span[0]]) and any(
            named and set(named.dopants) == set(parent["dopants"]) and _RESULT_OF.search(sent[:named.start])
            and not any(m["start"] <= cue.start() < m["end"] for m in mentions) for cue, named in cues):
        return Sample(UNDOPED)
    # "Y doping decreases it from BCFZ to BCFZY0.1 with values of 337 and 203 mS/cm, respectively"
    if paired and len(siblings) == 2 and span == min(siblings) and any(
            re.search(r'(?i)\bfrom\s+(?:the\s+)?$', sent[:m["start"]]) and re.match(r'\s+to\s', sent[m["end"]:]) for m in host):
        return Sample(PARENT)
    if cues and paired and len(siblings) > 1:
        lines_up = _in_two_lists(sent, parent, cues, undoped, siblings, span)
        if lines_up is not None:
            return lines_up
    # What stands inside the name of a doped sample is said already.
    cues = [(cue, named) for cue, named in cues
            if not (own and (named is None or cue.start() < parent["end"]))
            and not any(m.get("dopants") and not m.get("apart") and m["start"] <= cue.start() < m["end"] for m in mentions)]
    if not cues:
        return Sample(PARENT)

    # "doped LLZO, namely Al (0.36 eV), Ta (0.35 eV) and Nb (0.47 eV)"
    beside = _BRACKETED.search(sent, start, span[0])
    if beside and _symbol(beside.group(1)) in SYMBOLS and not _is_unit(sent, *beside.span(1)) and any(cue.end() <= beside.start() for cue, _ in cues):
        return _answer(_Named((_symbol(beside.group(1)),), False, beside.start()), parent, [], mentions)
    if _NUMBER_FROM.search(sent[:span[0]]) or any(a >= span[1] and _FOR_IT.match(sent[span[1]:a]) for a, _ in undoped):
        return Sample(PARENT)
    for_it = next((n for c, n in cues if n is not None and n.start >= span[1] and _FOR_DOPED.match(sent[span[1]:n.start])), None)
    if for_it:  # "6.5 × 10−6 S/cm was achieved for the LiBr-substituted material"
        return _answer(for_it, parent, [for_it], mentions)
    before = [(cue, named) for cue, named in cues if cue.end() <= span[0]]
    if before and before[-1][1] is None and _OF_ITSELF.search(sent, before[-1][0].end(), span[0]):
        return Sample(PARENT)
    last_undoped = max((b for _, b in undoped if b <= span[0]), default=-1)
    if before and before[-1][0].end() > last_undoped:
        cue, named = before[-1]
        if not _says_it_of(sent, cue, named, host, span) or (named is None and _named_again(sent, cue, host, span)) \
                or _has_its_own_name(sent, cue, host, siblings, span):
            return Sample(PARENT)
        explicit = any(_is_said_of(sent, c, host) for c, n in before if c is cue or (n and named and n.dopants == named.dopants))
        return _answer(named, parent, [n for _, n in before], mentions, explicit)
    if before or last_undoped >= 0:
        return Sample(PARENT)
    # "improved to 1.46 mS/cm through Ga-doping"
    cue, named = cues[0]
    if any(s[0] >= cue.end() and re.fullmatch(r'[^().;]{0,80}\([^()]{0,60}', sent[cue.end():s[0]]) for s in siblings):
        return Sample(PARENT)  # "LLZTO (0.22 eV) when doped with Al (0.30 eV)"
    lead = sent[span[1]:named.start if named and named.start >= span[1] else cue.start()]
    if len(lead) < 110 and _RESULT_OF.search(lead) and not _ANOTHER_STATEMENT.search(lead) \
            and not any(a >= span[1] and b <= cue.start() for a, b in undoped):
        return _answer(named, parent, [named], mentions)
    return Sample(PARENT)


def _says_it_of(sent: str, cue: "re.Match", named: Optional[_Named], host: Sequence[Dict[str, Any]], span: Span) -> bool:
    """Whether a doping word before a value speaks of the compound the value is tied to: "the doped LLZO", "doping in
    LLZO", "when suitably doped, LLZO …" — not of what it is made from ("substitution of phosphate by arsenate led to
    Na4Co7(AsO4)6"), nor of another sample ("at a higher doping amount the impurity LiBiS2 …")."""
    if named is None and not (_IMPROVES.search(sent, cue.end(), span[0]) or _BY.search(sent[:cue.start()])
                              or cue.group(1).lower() in ("doped", "substituted")):
        return False
    after = next((m for m in host if m["start"] >= cue.end()), None)
    if after is None or any(m["end"] <= cue.start() for m in host):
        return True  # named before the word, or in an earlier sentence
    if named is None and re.match(r'\s*(?:\([^()]*\)\s*)?,\s*whose\b', sent[after["end"]:]):
        return False  # "we test doping on Li2Ta2SiO8, whose lowest-energy structure exhibits 0.0004 mS/cm"
    between = sent[cue.end():after["start"]]
    if after["start"] >= span[1]:
        return named is not None or bool(_LEVEL.match(between))
    if re.fullmatch(rf'[\s-]+{_ADJECTIVES}', between) or _IN_IT.search(between) and not _PHRASE_END.search(between):
        return True
    if named is not None:
        return not _MADE.search(between)
    return bool(_BY.search(sent[:cue.start()]) and cue.group(1).lower() in ("doped", "doping"))


def _named_again(sent: str, cue: "re.Match", host: Sequence[Dict[str, Any]], span: Span) -> bool:
    """Whether the compound is named once more between a doping word that names no dopant and the value, by itself: "the
    conductivity of doped LTO also increases, as c-LTO exhibits a conductivity of 6.6 × 10−10 S/cm"."""
    said_of = next((m for m in host if m["start"] >= cue.end()), None)
    return said_of is not None and bool(re.fullmatch(rf'[\s-]+{_ADJECTIVES}', sent[cue.end():said_of["start"]])) and any(
        said_of["end"] < m["start"] < span[0] and not re.fullmatch(r'[\s,(]*', sent[said_of["end"]:m["start"]]) for m in host)


def _has_its_own_name(sent: str, cue: "re.Match", host: Sequence[Dict[str, Any]], siblings: Sequence[Span], span: Span) -> bool:
    """Whether a value comes after one of the doped sample, and has the bare compound's name right beside it: "NZSbSP:
    1.81 mS/cm, NZSP: 1.0 mS/cm", "0.33 eV vs. 0.41 eV for LZC"."""
    other = max((s for s in siblings if cue.end() <= s[0] and s[1] <= span[0]), default=None)
    if other is None or re.search(r'(?i)(?:\bto|[–−-])\s*[~≈∼]?\s*$', sent[:span[0]]):
        return False
    return any(not m.get("dopants") and (re.fullmatch(r'\s*[:(=]\s*(?:[^\s()]{1,8}\s*[=≈~:]\s*)?[~≈∼]?\s*', sent[m["end"]:span[0]])
                                         if other[1] <= m["start"] < span[0] else
                                         re.fullmatch(r'\s*(?:for|in|of)\s+(?:the\s+)?', sent[span[1]:m["start"]])) for m in host)


def _is_dopant(sent: str, mention: Dict[str, Any], cue: "re.Match") -> bool:
    """Whether a compound the sentence names is what was put in: "Nb2O5-doped", "doped with Y2O3", "Nb2O5 doping"."""
    if mention["end"] <= cue.start():
        return bool(re.fullmatch(rf'(?:\s*{_HYPHEN})?\s*(?:(?:,|and|or|/)?\s*{_LIST}\s*{_HYPHEN}?\s*)?', sent[mention["end"]:cue.start()]))
    return bool(re.fullmatch(rf'\s+(?:with|by|using)\s+{_MEASURE}(?:{_LIST}{_SEPARATOR})?', sent[cue.end():mention["start"]]))


def _is_said_of(sent: str, cue: "re.Match", host: Sequence[Dict[str, Any]]) -> bool:
    """Whether the compound is named right beside a doping word: "W-doped Li6.4La3Zr1.4Ta0.6O12", "Mg doping in LATP"."""
    return not host or any(re.fullmatch(rf'[\s-]+{_ADJECTIVES}', sent[cue.end():m["start"]]) or _IN_IT.search(sent[cue.end():m["start"]])
                           if m["start"] >= cue.end() else cue.start() - m["end"] < 45 for m in host)


def _answer(named: Optional[_Named], parent: Dict[str, Any], all_named: Sequence[Optional[_Named]], mentions: Sequence[Dict[str, Any]],
            explicit: bool = True) -> Sample:
    amounts = parent["elements"]
    if named is not None and written_out(parent, _missing(named.dopants, amounts), mentions):
        return Sample(DOPED, tuple(_missing(named.dopants, amounts)))
    if named is None:
        # "the doped LLZO", in a sentence that says with what: "Ga doping ... the doped sample shows".
        said = [n for n in all_named if n is not None and not n.apart and _missing(n.dopants, amounts)]
        if len({n.dopants for n in said}) == 1:
            named = said[0]
        elif any(n is not None and not _missing(n.dopants, amounts) for n in all_named):
            return Sample(PARENT)
        else:
            return Sample(UNNAMED) if _is_parent(amounts) else Sample(PARENT)
    missing = _missing(named.dopants, amounts)
    if not missing and any(len(elements_of(d)) > 2 for d in named.dopants):  # "LATP doped with Li3PO4"
        return Sample(DOPED, named.dopants)
    # The formula is that of the doped compound already, or of one of them: "Ge4+, Si4+ and Sn4+ … (Li6.6P0.4Ge0.6S5I: 5.4 mS/cm)".
    if not missing or (len(missing) < len(named.dopants) and (named.apart or not _is_parent(amounts))):
        return Sample(PARENT)
    # "the W-substituted sample (5.8 × 10−5 S/cm)" beside Li6.4La3Zr1.7Mo0.3O12: another member of the family.
    if named.apart or not (explicit or _is_parent(amounts) or parent.get("is_known_alias")):
        return Sample(UNNAMED)
    return Sample(DOPED, tuple(missing))


def written_out(parent: Dict[str, Any], dopants: Sequence[str], mentions: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The doped sample by its own formula, when the sentence writes it: "Fe3+-substituted Li2ZrCl6 (Li2.25Zr0.75Fe0.25Cl6)".
    It is the only definite composition made of the parent's elements and the dopants."""
    if not dopants:
        return None
    needed = {*parent["elements"], *(e for d in dopants for e in elements_of(d))}
    found = {m["formula"]: m for m in mentions if not m.get("dopants") and not m.get("is_known_alias")
             and isinstance(m.get("elements"), dict) and set(m["elements"]) == needed
             and all(isinstance(a, (int, float)) for a in m["elements"].values())}
    return next(iter(found.values())) if len(found) == 1 else None


def spelled_out(sent: str, named: Dict[str, Any], mentions: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The formula right after the name of a doped sample: "Cl- and Al-doped Li6PS5Cl (Li5.4Al0.1PS4.7Cl1.3)", "the co-doped
    LLZO composition (viz., Li6.2Al0.2Mg0.1La3Zr2O12)"."""
    after = next((m for m in mentions if m["start"] >= named["end"]), None)
    if after is None or not _SPELLED.fullmatch(sent[named["end"]:after["start"]]):
        return None
    if named.get("dopants"):
        return written_out(named, _missing(named.get("apart") or named["dopants"], named["elements"]), [after])
    more = after.get("elements")
    return after if isinstance(more, dict) and set(more) > set(named["elements"]) and not _is_parent(more) else None


def _in_two_lists(sent: str, parent: Dict[str, Any], cues: Sequence[Tuple["re.Match", Optional[_Named]]], undoped: Sequence[Span],
                  siblings: Sequence[Span], span: Span) -> Optional[Sample]:
    """"0.42, 0.30 and 0.28 eV for undoped, Al-doped and Ga-doped LLZO, respectively": the samples in their order. None when
    the sentence names one sample only, or each by a name of its own."""
    order = sorted(siblings)
    states: Dict[int, Tuple[str, ...]] = {a: () for a, _ in undoped}
    for _, named in cues:
        if named is not None and named.apart:
            states.update({named.start + k: g for k, g in enumerate(named.groups or [(d,) for d in named.dopants])})
        elif named is not None:
            states[named.start] = named.dopants
    if span not in order:
        return None
    # The values of one list: "is 0.572 eV, which decreases to 0.209 and 0.283 eV for Cl– and F–-doped samples, respectively".
    first = last = order.index(span)
    while first and _JOINED.fullmatch(sent[order[first - 1][1]:order[first][0]]):
        first -= 1
    while last + 1 < len(order) and _JOINED.fullmatch(sent[order[last][1]:order[last + 1][0]]):
        last += 1
    # "from 3.0 and 15.3 to 3.6 and 16.3 mS/cm for the Nb-doped samples": what comes after the next list is said of that one.
    until = order[last + 1][0] if last + 1 < len(order) else len(sent)
    samples = _line_up({a: s for a, s in states.items() if a < until}, cues, order[first:last + 1]) or _line_up(states, cues, order)
    if not samples:
        return None
    dopants = samples[span]
    if not dopants:
        return Sample(UNDOPED)
    missing = _missing(dopants, parent["elements"])
    return Sample(DOPED, tuple(missing)) if missing else Sample(PARENT)


def _line_up(states: Dict[int, Tuple[str, ...]], cues: Sequence[Tuple["re.Match", Optional[_Named]]],
             values: Sequence[Span]) -> Dict[Span, Tuple[str, ...]]:
    """The dopants of each value of a list, from the list of samples before it or after it that has as many; {} without."""
    if len(values) < 2:
        return {}
    ordered = sorted(states.items())
    lists = [[s for a, s in ordered if a < values[0][0]], [s for a, s in ordered if a >= values[-1][1]]]
    lists += [[s for k, s in enumerate(one) if not k or s != one[k - 1]] for one in lists]  # "mono-doped with Ta doping"
    # "Mn/Ti/V-doped LiFePO4 shows 0.39, 0.28 and 0.17 eV, respectively": as many dopants as values, and no co-doping.
    lists += [[(d,) for d in named.dopants] for cue, named in cues if named is not None and not _TOGETHER.match(cue.group())]
    return next((dict(zip(values, one)) for one in lists if len(one) == len(values)), {})


def undoped(named: Dict[str, Any]) -> Dict[str, Any]:
    """The mention of a doped sample, as the compound it is named after."""
    return {k: v for k, v in {**named, "formula": named.get("parent", named["formula"])}.items() if k not in ("dopants", "parent", "apart")}


def doped(parent: Dict[str, Any], dopants: Sequence[str]) -> Dict[str, Any]:
    """The mention of a parent compound, as the sample doped with these: its own material, with the parent's composition."""
    name = parent.get("parent", parent["formula"])
    return {**parent, "formula": f"{'-'.join(dopants)}-doped {name}", "dopants": list(dopants), "parent": name, "apart": ()}
