"""The compounds a paper names in words: "lithium lanthanum zirconate", "lithium cobalt oxide", "lithium titanate".

Two sources, in this order:
  - the paper itself: "lithium scandium phosphate (Li3Sc2(PO4)3)" says what the name stands for in that paper (`defined`);
  - COMPOUNDS, the composition a name is usually written for.

Only a name that fixes a composition is here. A family ("lithium argyrodite", "garnet", "Prussian blue analogue", "lithium
nickel manganese cobalt oxide" without its ratio) has none, and a value given for one stays without a formula. A liquid
electrolyte is a mixture: liquids.py names it."""
import re
from typing import Dict, Iterator, List, NamedTuple, Optional, Set, Tuple

_LLZO, _LLZTO, _LLTO = "Li7La3Zr2O12", "Li6.4La3Zr1.4Ta0.6O12", "Li0.33La0.56TiO3"
_LATP, _LAGP, _NZSP = "Li1.3Al0.3Ti1.7(PO4)3", "Li1.5Al0.5Ge1.5(PO4)3", "Na3Zr2Si2PO12"
_LGPS, _LSNPS, _LSIPS = "Li10GeP2S12", "Li10SnP2S12", "Li10SiP2S12"

# A space stands for any run of spaces and hyphens ("lithium-iron-phosphate"). British and misspelt forms are
# read too (_SPELLINGS). The longest name wins.
SOLID_ELECTROLYTES: Dict[str, str] = {
    # garnets and perovskites
    "lithium lanthanum zirconate": _LLZO, "lithium lanthanum zirconium oxide": _LLZO, "lanthanum lithium zirconate": _LLZO,
    "lithium lanthanum zirconium garnet": _LLZO,
    "lithium lanthanum zirconium tantalum oxide": _LLZTO, "lithium lanthanum tantalum zirconium oxide": _LLZTO,
    "lithium lanthanum zirconium tantalate": _LLZTO, "lithium lanthanum zirconate tantalate": _LLZTO,
    "lithium lanthanum titanate": _LLTO, "lithium lanthanum titanium oxide": _LLTO,
    "lanthanum lithium titanate": _LLTO, "lanthanum lithium titanium oxide": _LLTO,
    "lithium lanthanum titanate oxide": _LLTO, "lithium lanthanum zirconate oxide": _LLZO,
    # NASICON phosphates
    "lithium aluminum titanium phosphate": _LATP, "lithium titanium aluminum phosphate": _LATP,
    "lithium aluminum germanium phosphate": _LAGP, "lithium germanium aluminum phosphate": _LAGP,
    "lithium titanium phosphate": "LiTi2(PO4)3", "lithium germanium phosphate": "LiGe2(PO4)3",
    "lithium zirconium phosphate": "LiZr2(PO4)3", "sodium zirconium phosphate": "NaZr2(PO4)3",
    "sodium titanium phosphate": "NaTi2(PO4)3",
    "sodium zirconium silicon phosphate": _NZSP, "sodium zirconium silicophosphate": _NZSP,
    "sodium zirconium phosphosilicate": _NZSP, "sodium zirconium silicate phosphate": _NZSP,
    "sodium zirconium phosphate silicate": _NZSP, "sodium zirconium silicon phosphorus oxide": _NZSP,
    # LiPON and β-alumina (β: Na2O·11Al2O3, β″: Na2O·5Al2O3)
    "lithium phosphorus oxynitride": "Li2.9PO3.3N0.46",
    "sodium beta alumina": "NaAl11O17", "sodium beta″ alumina": "NaAl5O8",
    "na beta alumina": "NaAl11O17", "na beta″ alumina": "NaAl5O8", "beta″ alumina": "NaAl5O8",
    # sulfides
    "lithium germanium thiophosphate": _LGPS, "lithium germanium phosphorus sulfide": _LGPS,
    "lithium germanium phosphorus thiophosphate": _LGPS, "lithium germanium phosphosulfide": _LGPS,
    "lithium tin thiophosphate": _LSNPS, "lithium tin phosphorus sulfide": _LSNPS,
    "lithium silicon thiophosphate": _LSIPS, "lithium silicon phosphorus sulfide": _LSIPS,
    "lithium thiophosphate": "Li3PS4", "lithium orthothiophosphate": "Li3PS4", "lithium tetrathiophosphate": "Li3PS4",
    "sodium thiophosphate": "Na3PS4", "sodium tetrathiophosphate": "Na3PS4",
    "sodium thioantimonate": "Na3SbS4", "sodium antimony sulfide": "Na3SbS4", "lithium thiostannate": "Li4SnS4",
    "lithium phosphorus sulfur chloride": "Li6PS5Cl", "lithium phosphorus sulfide chloride": "Li6PS5Cl",
    "lithium phosphorus sulfochloride": "Li6PS5Cl", "lithium thiophosphate chloride": "Li6PS5Cl",
    "lithium phosphorus sulfur bromide": "Li6PS5Br", "lithium phosphorus sulfide bromide": "Li6PS5Br",
    "lithium phosphorus sulfobromide": "Li6PS5Br", "lithium thiophosphate bromide": "Li6PS5Br",
    "lithium phosphorus sulfur iodide": "Li6PS5I", "lithium phosphorus sulfide iodide": "Li6PS5I",
    "lithium thiophosphate iodide": "Li6PS5I",
    # halides, antiperovskites, hydrides
    "lithium yttrium chloride": "Li3YCl6", "lithium yttrium bromide": "Li3YBr6", "lithium indium chloride": "Li3InCl6",
    "lithium indium bromide": "Li3InBr6", "lithium scandium chloride": "Li3ScCl6", "lithium erbium chloride": "Li3ErCl6",
    "lithium ytterbium chloride": "Li3YbCl6", "lithium zirconium chloride": "Li2ZrCl6",
    "lithium tantalum oxychloride": "LiTaOCl4", "lithium niobium oxychloride": "LiNbOCl4",
    "sodium yttrium chloride": "Na3YCl6", "sodium zirconium chloride": "Na2ZrCl6",
    "lithium tetrachloroaluminate": "LiAlCl4", "sodium tetrachloroaluminate": "NaAlCl4",
    "lithium borohydride": "LiBH4", "sodium borohydride": "NaBH4", "magnesium borohydride": "Mg(BH4)2",
    "calcium borohydride": "Ca(BH4)2", "lithium amide": "LiNH2",
    "lithium closo dodecaborate": "Li2B12H12", "sodium closo dodecaborate": "Na2B12H12",
    # the compounds of an interphase
    "lithium nitride": "Li3N", "lithium fluoride": "LiF", "lithium chloride": "LiCl", "lithium bromide": "LiBr",
    "lithium iodide": "LiI", "lithium oxide": "Li2O", "lithium sulfide": "Li2S", "lithium phosphate": "Li3PO4",
    "lithium orthophosphate": "Li3PO4", "lithium phosphide": "Li3P", "lithium carbonate": "Li2CO3", "lithium hydroxide": "LiOH",
    "lithium peroxide": "Li2O2", "lithium hydride": "LiH", "lithium orthosilicate": "Li4SiO4", "lithium metasilicate": "Li2SiO3",
    "lithium niobate": "LiNbO3", "lithium tantalate": "LiTaO3", "lithium zirconate": "Li2ZrO3", "lithium aluminate": "LiAlO2",
    "sodium fluoride": "NaF", "sodium chloride": "NaCl", "sodium bromide": "NaBr", "sodium iodide": "NaI",
    "sodium oxide": "Na2O", "sodium sulfide": "Na2S", "sodium carbonate": "Na2CO3", "sodium phosphate": "Na3PO4",
    "sodium phosphide": "Na3P",
    # conductors of other ions
    "silver iodide": "AgI", "lead fluoride": "PbF2",
}
CATHODES: Dict[str, str] = {
    "lithium cobalt oxide": "LiCoO2", "lithium cobalt dioxide": "LiCoO2", "lithium cobaltate": "LiCoO2",
    "lithium cobaltite": "LiCoO2", "lithium nickel oxide": "LiNiO2", "lithium nickelate": "LiNiO2",
    "lithium manganese oxide": "LiMn2O4", "lithium manganate": "LiMn2O4", "lithium manganese spinel": "LiMn2O4",
    "lithium nickel manganese oxide": "LiNi0.5Mn1.5O4", "lithium manganese nickel oxide": "LiNi0.5Mn1.5O4",
    "lithium nickel manganese spinel": "LiNi0.5Mn1.5O4",
    "lithium nickel cobalt aluminum oxide": "LiNi0.8Co0.15Al0.05O2",
    "lithium iron phosphate": "LiFePO4", "lithium ferrophosphate": "LiFePO4", "lithium ferrous phosphate": "LiFePO4",
    "lithium iron orthophosphate": "LiFePO4", "lithium manganese phosphate": "LiMnPO4",
    "lithium cobalt phosphate": "LiCoPO4", "lithium nickel phosphate": "LiNiPO4",
    "lithium vanadium phosphate": "Li3V2(PO4)3", "lithium vanadyl phosphate": "LiVOPO4",
    "lithium vanadium fluorophosphate": "LiVPO4F", "lithium vanadium phosphate fluoride": "LiVPO4F",
    "lithium iron silicate": "Li2FeSiO4", "lithium manganese silicate": "Li2MnSiO4", "lithium iron borate": "LiFeBO3",
    "lithium iron fluorosulfate": "LiFeSO4F", "lithium iron sulfate fluoride": "LiFeSO4F",
    "sodium vanadium phosphate": "Na3V2(PO4)3", "sodium vanadium fluorophosphate": "Na3V2(PO4)2F3",
    "sodium vanadium phosphate fluoride": "Na3V2(PO4)2F3", "sodium iron phosphate": "NaFePO4",
    "sodium iron pyrophosphate": "Na2FeP2O7", "sodium iron fluorophosphate": "Na2FePO4F",
    "sodium cobalt oxide": "NaCoO2", "sodium cobaltate": "NaCoO2", "sodium iron oxide": "NaFeO2",
    "sodium chromium oxide": "NaCrO2", "sodium chromite": "NaCrO2", "sodium nickel oxide": "NaNiO2",
    "prussian white": "Na2Fe2(CN)6",
    "iron phosphate": "FePO4", "vanadium pentoxide": "V2O5", "manganese dioxide": "MnO2", "iron disulfide": "FeS2",
    "titanium disulfide": "TiS2", "molybdenum trioxide": "MoO3", "copper fluoride": "CuF2", "iron trifluoride": "FeF3",
    "bismuth fluoride": "BiF3", "zinc manganate": "ZnMn2O4", "zinc manganese oxide": "ZnMn2O4",
}
ANODES: Dict[str, str] = {
    "lithium titanate": "Li4Ti5O12", "lithium titanium oxide": "Li4Ti5O12", "lithium titanate oxide": "Li4Ti5O12",
    "lithium titanate spinel": "Li4Ti5O12", "sodium trititanate": "Na2Ti3O7",
    "graphite": "C", "hard carbon": "C", "soft carbon": "C", "silicon": "Si",
    "lithium metal": "Li", "metallic lithium": "Li", "sodium metal": "Na", "metallic sodium": "Na",
    "potassium metal": "K", "metallic potassium": "K", "magnesium metal": "Mg", "metallic magnesium": "Mg",
    "zinc metal": "Zn", "metallic zinc": "Zn", "calcium metal": "Ca", "metallic calcium": "Ca",
    "silicon monoxide": "SiO", "silicon suboxide": "SiO", "tin oxide": "SnO2", "tin dioxide": "SnO2", "tin monoxide": "SnO",
    "tin disulfide": "SnS2", "titanium dioxide": "TiO2", "zinc oxide": "ZnO",
    "nickel oxide": "NiO", "cupric oxide": "CuO", "cuprous oxide": "Cu2O", "molybdenum disulfide": "MoS2",
    "molybdenum dioxide": "MoO2", "tungsten trioxide": "WO3", "niobium pentoxide": "Nb2O5",
    "titanium niobium oxide": "TiNb2O7", "niobium titanium oxide": "TiNb2O7", "titanium niobate": "TiNb2O7",
    "black phosphorus": "P", "red phosphorus": "P",
}
# The salts of liquid electrolytes whose formula is read as one: what they give a conductivity to is a solution (liquids.py).
SALTS: Dict[str, str] = {
    "lithium hexafluorophosphate": "LiPF6", "lithium perchlorate": "LiClO4", "lithium tetrafluoroborate": "LiBF4",
    "lithium hexafluoroarsenate": "LiAsF6", "lithium nitrate": "LiNO3",
    "sodium hexafluorophosphate": "NaPF6", "sodium perchlorate": "NaClO4", "sodium tetrafluoroborate": "NaBF4",
    "potassium hexafluorophosphate": "KPF6", "potassium chloride": "KCl",
    "zinc sulfate": "ZnSO4", "zinc chloride": "ZnCl2", "magnesium chloride": "MgCl2", "aluminum chloride": "AlCl3",
}
COMPOUNDS: Dict[str, str] = {**SALTS, **ANODES, **CATHODES, **SOLID_ELECTROLYTES}

# The element a word of a compound's name stands for.
_ELEMENTS = {
    "lithium": "Li", "sodium": "Na", "potassium": "K", "rubidium": "Rb", "cesium": "Cs", "caesium": "Cs", "magnesium": "Mg",
    "calcium": "Ca", "strontium": "Sr", "barium": "Ba", "aluminum": "Al", "aluminium": "Al", "gallium": "Ga", "indium": "In",
    "silicon": "Si", "germanium": "Ge", "tin": "Sn", "antimony": "Sb", "bismuth": "Bi", "boron": "B", "scandium": "Sc",
    "yttrium": "Y", "lanthanum": "La", "cerium": "Ce", "praseodymium": "Pr", "neodymium": "Nd", "samarium": "Sm",
    "gadolinium": "Gd", "dysprosium": "Dy", "holmium": "Ho", "erbium": "Er", "ytterbium": "Yb", "lutetium": "Lu",
    "titanium": "Ti", "zirconium": "Zr", "hafnium": "Hf", "vanadium": "V", "niobium": "Nb", "tantalum": "Ta",
    "chromium": "Cr", "molybdenum": "Mo", "tungsten": "W", "manganese": "Mn", "iron": "Fe", "cobalt": "Co", "nickel": "Ni",
    "copper": "Cu", "silver": "Ag", "zinc": "Zn", "phosphorus": "P", "phosphorous": "P", "sulfur": "S", "sulphur": "S",
}
_ELEMENT = "(?:" + "|".join(sorted(_ELEMENTS, key=len, reverse=True)) + ")"
_GAP = r"[\s‑‒–-]+"
_SPELLINGS = (("aluminum", "alumini?um"), ("sulf", "sul(?:f|ph)"), ("phosphorus", "phosphoro?us"),
              ("oxynitride", "oxy-?nitride"), ("beta″ alumina", r"(?:beta|β)\s?(?:″|''|′′|\"|”|’’|[\s-]double[\s-]prime)[\s-]*(?:alumina|Al2O3)"),
              ("beta alumina", r"(?:beta|β)[\s-]*(?:alumina|Al2O3)"))
# More of a compound's name after one ("lithium iron phosphate fluoride", "lithium metal oxide"), or what makes it a part of a
# sample that has another composition ("lithium niobate-coated NMC811"), a class ("lithium thiophosphate glasses") or a solution.
_GOES_ON = re.compile(
    r"(?i)[\s‑‒–-]+(?:fluorides?|chlorides?|bromides?|iodides?|halides?|(?:di)?oxides?|sul(?:f|ph)ides?|nitrides?|carbides?|oxycarbides?|"
    r"phosphates?|sul(?:f|ph)ates?|silicates?|borates?|hydroxides?|hydrates?|monohydrate|dihydrate|coatings?|like|wafers?|substrates?|"
    r"glass(?:es)?|solutions?|derivatives?|famil(?:y|ies)|precursors?)\b(?!\s*=)"
    r"|[‑‒–-]\s?(?:coated|doped|modified|substituted|containing|rich|free|type|[a-z]+(?:ide|ate)s?)\b"
    r"|\s+(?:or|and)\s+(?:fluoride|chloride|bromide|iodide|oxide|sulfide|selenide|borohydride)s?\b")
# A name of two words is as often a class ("sodium sulfide superionic conductors", "lithium thiophosphate electrolytes") or
# what a sample was made from ("synthesized from sodium carbonate").
_A_CLASS = re.compile(r"(?i)[\s‑‒–-]+(?:solid|super\s?-?ionic|ionic|ion|fast|glass\w*|amorphous|electrolytes?|(?:super)?conductors?|based|phases|systems?|SEs?|"
                      r"SSEs?|compounds|materials)\b")
_MADE_FROM = re.compile(r"(?i)\b(?:from|using|(?:mixed|mixing|react\w*|mill\w*|dop\w*|treat\w*)(?:\s+with)?|excess|addition\s+of|add\w*)\s+(?:[a-z-]+\s+)?$")
# ... and before one: "indium tin oxide", "calcium lithium titanate" (unlike "tantalum-doped ..." and "silicon-graphite").
_GOES_BEFORE = re.compile(rf"(?i)\b{_ELEMENT}[\s‑‒–-]+$")
_ALONE = re.compile(rf"(?i)metallic|(?!{_ELEMENT}{_GAP})|{_ELEMENT}{_GAP}metal\b")


def _pattern(name: str) -> str:
    """The regular expression of a name: its words with any gap between them, in any spelling."""
    for plain, written in _SPELLINGS:
        name = name.replace(plain, f"\0{_SPELLINGS.index((plain, written))}\0")
    parts = re.split(r"(\0\d+\0| )", name)
    return "".join(_SPELLINGS[int(p[1:-1])][1] if p.startswith("\0") else _GAP if p == " " else re.escape(p) for p in parts)


def _key(written: str) -> str:
    """A name as the paper wrote it, for a comparison: lower case, single spaces, one spelling."""
    text = re.sub(_GAP, " ", written.lower())
    return text.replace("aluminium", "aluminum").replace("sulph", "sulf").replace("phosphorous", "phosphorus")


_BY_LENGTH = sorted(COMPOUNDS, key=len, reverse=True)
# The first words of the names: a text with none of them names nothing, and only where one stands can a name begin.
_FIRST = sorted({re.split(r"[ ″]", name)[0].replace("aluminum", "alumin") for name in COMPOUNDS} | {"β"}, key=len, reverse=True)
_NAMES = re.compile(r"(?i)(?<![\w.])(?=" + "|".join(_FIRST) + ")(?:" + "|".join(f"({_pattern(name)})" for name in _BY_LENGTH) + r")(?![A-Za-z\d])")
# A name as a paper can define it: elements, then an anion ("lithium scandium phosphate").
_ANY_NAME = re.compile(
    rf"(?i)(?<![\w.]){_ELEMENT}(?:{_GAP}(?:{_ELEMENT}|ortho\w*|pyro\w*|thio\w*|oxy\w*))*{_GAP}"
    r"(?:\w*(?:phosphates?|sul(?:f|ph)ides?|sul(?:f|ph)ates?|oxides?|nitrides?|halides?|fluorides?|chlorides?|bromides?|iodides?|"
    r"silicates?|borates?|hydrides?|selenides?|tellurides?|titanate|zirconate|hafnate|niobate|tantalate|stannate|germanate|gallate|"
    r"aluminate|tungstate|molybdate|vanadate|manganate|cobaltate|nickelate|ferrite|antimonate|arsenate|antimonide|phosphide))"
    r"(?![A-Za-z\d])")
_OPENS = re.compile(r"\s*[(\[,]?\s*")
_BRACKET = re.compile(r"\s*[(\[]\s*")


class Named(NamedTuple):
    start: int
    end: int
    formula: str


def _is_whole(text: str, m: "re.Match[str]") -> bool:
    """Whether a name found in a text is a whole one, and the material itself."""
    if _GOES_ON.match(text, m.end()):
        return False
    before = text[max(0, m.start() - 40):m.start()]
    if _ALONE.match(m.group()):
        return not m.group().lower().startswith("metallic") or is_the_element(text, m.start(), m.end())
    if len(re.split(_GAP, m.group())) == 2 and (_A_CLASS.match(text, m.end()) or _MADE_FROM.search(before)):
        return False
    return not _GOES_BEFORE.search(before)


def find(text: str, own: Optional[Dict[str, str]] = None) -> Iterator[Named]:
    """Every compound the text names in words. `own` are the names the paper defines itself (`defined`): they come first."""
    taken: List[Tuple[int, int]] = []
    lowered = text.lower()
    if not any(word in lowered for word in _FIRST) and not own:
        return
    if own:
        for m in _ANY_NAME.finditer(text):
            formula = own.get(_key(m.group()))
            if formula and _is_whole(text, m):
                taken.append(m.span())
                yield Named(m.start(), m.end(), formula)
    for m in _NAMES.finditer(text):
        if any(a < m.end() and m.start() < b for a, b in taken):
            continue
        if _is_whole(text, m):
            yield Named(m.start(), m.end(), COMPOUNDS[_BY_LENGTH[m.lastindex - 1]])


# An element is what a paper puts beside a conductivity (an electrode, a coating, a filler) without it being its own, but for
# "the diffusion coefficient of Li in graphite", "the activation energy for diffusion within hard carbon".
_IN_AN_ELEMENT = re.compile(r"(?i)\b(?:diffusi\w+|conductivit\w+|energ\w+|barriers?|D)\b[^.;,()]{0,60}?\b(?:of|in|within|through|inside|into)\s+"
                            r"(?:the\s+|a\s+)?(?:(?:natural|synthetic|pristine|bulk|amorphous|crystalline|expanded|pure|bilayer|layered)\s+)?$")
_NOT_ITSELF = re.compile(r"(?i)[\s‑‒–-]*(?:plating|deposition|stripping|dissolution|nucleation|corrosion|batter\w+|cells?|current|powders?\s+mix|"
                         r"crucible|dies?|based|and\s+LL|\||/)")


def is_the_element(text: str, start: int, end: int) -> bool:
    """Whether a value of a sentence can be of an element it names in words at start–end: graphite, silicon, lithium metal."""
    return bool(_IN_AN_ELEMENT.search(text[max(0, start - 120):start])) and not _NOT_ITSELF.match(text, end)


def may_define(text: str) -> bool:
    """Whether a text names a compound in words right before a bracket, so that `defined` is worth asking."""
    return ("(" in text or "[" in text) and any(_BRACKET.match(text, m.end()) for m in _ANY_NAME.finditer(text))


def defined(text: str, formulas: List[Tuple[int, int, str, Dict[str, float]]]) -> Iterator[Tuple[str, str]]:
    """(name, formula) for every name the text gives the formula of: "lithium scandium phosphate (Li3Sc2(PO4)3)". `formulas`
    are those of the text: (start, end, formula, elements)."""
    at = {start: (end, formula, elements) for start, end, formula, elements in formulas}
    for m in _ANY_NAME.finditer(text):
        opened = _BRACKET.match(text, m.end())
        end, formula, elements = at.get(opened.end(), (0, "", {})) if opened else (0, "", {})
        if not formula or not re.match(r"\s*[)\],;]", text[end:]) or not _is_whole(text, m):
            continue
        words = [_ELEMENTS[w] for w in re.findall(r"[a-z]+", m.group().lower()) if w in _ELEMENTS]
        if len(elements) > 1 and all(symbol in elements for symbol in words):
            yield _key(m.group()), formula


def written_out(elements: Dict[str, float], formulas: List[Tuple[str, Set[str]]]) -> bool:
    """Whether the sentence writes the compound of a name out, by its elements: "Li3Ta3O4Cl10, a lithium tantalum oxychloride",
    "Ta-doped lithium lanthanum zirconate, Li6.4La3Zr1.4Ta0.6O12", "LiBH4-LiI ... lithium borohydride"."""
    named = set(elements)
    return len(named) > 1 and any(named == other or (named < other and (len(named) > 3 or "-" in formula)) for formula, other in formulas)


def beside(text: str, named: Named, starts: List[int], ends: List[int]) -> bool:
    """Whether the formula or the abbreviation of a name stands right beside it: "lithium titanate (Li4Ti5O12)", "LLZTO (lithium
    lanthanum zirconium oxide)". That one tells the composition, and the two are one mention. `written_out` is the
    same for a formula anywhere in the sentence."""
    return any(named.end <= s and _OPENS.fullmatch(text, named.end, s) for s in starts) \
        or any(e <= named.start and _BRACKET.fullmatch(text, e, named.start) for e in ends)
