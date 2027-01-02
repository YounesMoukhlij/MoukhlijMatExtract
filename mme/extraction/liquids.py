"""The liquid electrolytes a sentence names: "1 M LiPF6 in EC/DMC", "[EMIM][TFSI]", "aqueous ZnSO4", "water-in-salt electrolyte".

A liquid electrolyte is a mixture (salts, solvents, their amounts), so no formula says what it is. Its value is kept among
those without a formula, under its name ("no formula: 1 M LiPF6 in EC/DMC"), and is neither ranked nor classified. This is the
same in an electrolyte, a cathode and an anode database. A salt or a solvent in a polymer or a gel is no liquid."""
import re
from functools import lru_cache
from typing import Any, Dict, List, Sequence, Set, Tuple

Span = Tuple[int, int]

_NUM = r"\d+(?:\.\d+)?"
# An amount of salt: "1 M", "1.0 mol L−1", "21 m", "2 mol/kg".
_AMOUNT = rf"{_NUM}\s?(?:M|m|N|molal|molar|mol\s?(?:/|·|\s|per\s)?\s?(?:L|l|dm|kg)(?:\s?[−–-]?\s?[13])?(?:\s?[−–-]\s?1)?)(?![A-Za-z\d])"
_IMIDE = (r"(?:bis\s?[(\[]{1,2}\s?(?:trifluoromethyl|trifluoromethane|fluoro)\)?\s?-?\s?sul(?:f|ph)onyl\s?[)\]]?\s?-?\s?(?:imide|amide)"
          r"|bis\s?\(?(?:trifluoromethane|fluoro)sul(?:f|ph)on(?:yl)?\)?\s?-?\s?(?:imide|imidate|amide))")
_ANION_WORDS = (rf"(?:{_IMIDE}|hexafluorophosphate|tetrafluoroborate|hexafluoroarsenate|perchlorate|triflate|trifluoromethane\s?-?sul(?:f|ph)onate|"
                r"bis\s?\(?oxalat[oe]\)?\s?-?borate|difluoro\s?\(?oxalato\)?\s?-?borate|dicyanamide|nitrate|sul(?:f|ph)ate|acetate|chloride|"
                r"tetrachloroaluminate|hydroxide)")
_METAL_WORDS = r"(?:lithium|sodium|potassium|magnesium|calcium|zinc|alumini?um|ammonium)"
# The salts by formula or abbreviation. Those of _ONLY_DISSOLVED are never studied as solids of their own.
_ONLY_DISSOLVED = (
    r"(?:(?:Li|Na|K)(?:PF6|BF4|ClO4|AsF6|TFSI|TFSA|FSI|FSA|BETI|FTFSI|OTf|Tf|CF3SO3|SO3CF3|CSO3F3|BOB|DFOB|ODFB|TDI|PO2F2|BPh4|OAc|Ac)"
    r"|(?:Li|Na|K)?N\(S(?:O2CF3|O2F)\)2|(?:Li|Na|K)N\((?:SO2CF3|CF3SO2|SO2F|FSO2)\)2"
    r"|(?:Mg|Ca|Zn)\((?:TFSI|FSI|OTf|CF3SO3|SO3CF3|ClO4|BF4|PF6|OAc|CH3COO|NO3)\)2|Al\((?:OTf|CF3SO3|TFSI|NO3|ClO4)\)3)")
_OTHER_SALTS = (r"(?:LiNO3|LiCl|LiBr|LiI|LiOH|Li2SO4|NaNO3|NaCl|NaOH|Na2SO4|KNO3|KCl|KOH|K2SO4|MgCl2|MgSO4|CaCl2|ZnSO4|ZnCl2|ZnBr2|ZnI2|"
                r"AlCl3|Al2\(SO4\)3|H2SO4|H3PO4|HCl|NH4Cl|\(NH4\)2SO4)")
_SALT_NAME = rf"(?i:{_METAL_WORDS}[\s-]+{_ANION_WORDS})(?:\s?\([A-Za-z\d()]{{3,12}}\))?"
_SALT = rf"(?:{_ONLY_DISSOLVED}|{_OTHER_SALTS}|{_SALT_NAME})(?![A-Za-z\d])"
_SOLVENT_NAME = (r"(?i:(?:(?:fluoro)?ethylene|propylene|dimethyl|diethyl|ethyl[\s-]?methyl|methyl[\s-]?ethyl|vinylene)[\s-]+carbonates?|"
                 r"(?:mono|di|tri|tetra)?glymes?|(?:1,\s?[23]-)?di(?:methoxyethane|oxolane|oxane)|(?:tri|tetra)?(?:ethylene\s+glycol\s+dimethyl\s+ether)|"
                 r"acetonitrile|succinonitrile|sul(?:f|ph)olane|(?:γ-|gamma-)?butyrolactone|dimethyl\s+sul(?:f|ph)oxide|(?:2-methyl)?tetrahydrofuran|"
                 r"(?:trimethyl|triethyl)\s+phosphate|(?:methyl|ethyl)\s+(?:acetate|propionate|butyrate)|carbonate\s+(?:solvents?|mixtures?)|"
                 r"carbonates|water)")
_SOLVENT = (rf"(?:{_SOLVENT_NAME}|EC|PC|DMC|DEC|EMC|FEC|VC|DOL|DME|DEGDME|TEGDME|DMSO|DMF|DMAc|NMP|THF|MeTHF|2-MeTHF|AN|ACN|MeCN|SL|GBL|TMP|TEP|"
            r"BTFE|TTE|HFE|TFEP|FEMC|EA|MA|MP|EP|G[1-4]|H2O|D2O)(?:\s?\([A-Z\d][A-Za-z\d]{1,6}\))?(?![A-Za-z\d])")
_RATIO = (rf"(?:\s?\(?\s?{_NUM}(?:\s?[:/]\s?{_NUM})+(?:\s?,)?(?:\s?(?:by\s+(?:volume|vol\.?|weight|wt\.?)|"
         rf"(?:v|w)\s?[/:]\s?(?:v|w)(?:\s?/\s?(?:v|w))?|(?:vol|wt)\.?\s?%?))?\s?\)?)")
_SOLVENTS = rf"{_SOLVENT}(?:(?:\s?[:/+–−-]\s?|\s?,\s?(?:and\s+)?|\s+and\s+){_SOLVENT})*(?:{_RATIO}(?![A-Za-z\d]))?"
_SALTS = rf"(?:{_AMOUNT}\s+)?{_SALT}(?:(?:\s?[+–/-]\s?|\s+and\s+)(?:{_AMOUNT}\s+)?{_SALT})*"
# Ionic liquids: a cation with its anion, by abbreviation or by name.
_CATION = (r"(?:E(?:t)?M(?:IM|Im|im|I)|B(?:u)?M(?:IM|Im|im|I)|[PHO]M(?:IM|Im|im)|C\d{1,2}(?:C1)?[Mm][Ii][Mm]|"
             r"C\dmpyr|P(?:YR|yr)\s?\d{2}|MPP(?:yr|y)|P1[34]|PP1[34]|"
           r"N\d{4}|DEME|TEA|BMP(?:yr)?|EMPyrr?|BMPyrr?)")
_ANION = r"(?:TFSI|TFSA|FSI|FSA|NTf2|N\(Tf\)2|Tf2N|BF4|PF6|OTf|TfO|DCA|N\(CN\)2|Cl|Br|I|AlCl4|Al2Cl7|OAc|SCN|FTFSI)"
_IONIC = (rf"\[?{_CATION}\]?\+?\s?[-–]?\s?\[?{_ANION}\]?[−-]?(?![A-Za-z\d])(?:\s?[-–/:]\s?AlCl3)?"
          rf"|AlCl3\s?[-–/:]\s?[(\[]{{0,2}}{_CATION}\]?\s?{_ANION}\)?"
          rf"|(?:AlCl3\s?[-–/:]\s?)?(?i:(?:[\w,()]|-\s?(?=\d)|-)*(?:imidazolium|pyrrolidinium|piperidinium|pyridinium|ammonium|phosphonium))\s+"
          rf"(?i:{_ANION_WORDS}|bromide|iodide)(?:\s?\(\[?{_CATION}\]?\s?-?\[?{_ANION}\]?\))?")
_KIND = (r"(?i:(?:(?:room[\s-]temperature|deep|highly|localized|dilute|commercial|conventional|traditional|common|standard|state-of-the-art|"
         r"non-?flammable|fluorinated)\s+)*"
         r"(?:(?:organic|non-?aqueous|aqueous|alkaline|(?:carbonate|ether|ester|nitrile|glyme|sul(?:f|ph)one|water|phosphate)(?:[\s-]based)?|"
         r"(?:high[\s-])?concentrat(?:ed|ion)|water-in-(?:bi)?salt|hydrate[\s-]melt|eutectic|ionic[\s-]liquid(?:[\s-]based)?|molten[\s-]salts?)\s+"
         r"(?:liquid\s+)?electrolytes?|(?:organic\s+)?liquid\s+(?:organic\s+)?electrolytes?|ionic\s+liquids?|eutectic\s+solvents?|"
         r"electrolyte\s+solutions?))")
_NAME = re.compile(
    rf"(?<![\w\])@/–-])(?:"
    rf"(?P<solution>{_SALTS}\s*(?:,\s*)?(?:dissolved\s+)?(?:in\s+(?:a\s+|the\s+)?(?:(?:mixture|mixed\s+solvents?|solution)\s+of\s+)?|"
    rf"[/:–-]\s?|\s?\+\s?|\s)\(?(?:{_NUM}(?:\s?:\s?{_NUM})+\s+)?{_SOLVENTS}"
    rf"|{_SOLVENTS}\s?(?:[:+/–-]|\bin\b|\bwith\b|\bcontaining\b)\s?{_SALTS}"
    rf"|{_AMOUNT}\s+(?:aqueous\s+)?{_SALT}(?:(?:\s*[+–/-]\s*|\s+and\s+(?={_NUM}))(?:{_AMOUNT}\s+)?{_SALT})*"
    rf"(?:\s+(?:aqueous\s+)?(?:solutions?|electrolytes?))?"
    rf"|(?:aqueous\s+)?{_SALT}\s+(?:aqueous\s+)?(?:solutions?|electrolytes?)|aqueous\s+{_SALT})"
    rf"|(?P<ionic>{_IONIC})|(?P<kind>{_KIND}))")
_DISSOLVED = re.compile(r"(?i)\bliquids?\b|\belectrolytes?\b|\bsolutions?\b|\bsolvents?\b|\bcarbonates?\b|glymes?\b")
_ALONE = re.compile(rf"(?<![\w\])@/–-]){_ONLY_DISSOLVED}(?![A-Za-z\d])")  # "LiPF6 in the electrolyte": of its solution
# What makes it no liquid, or the value another one's: a polymer, a solid, a cell.
_POLYMER = re.compile(
    r"(?:\b|(?<=-))(?:PEO|PAN|PVDF|PMMA|PPC|PEGDA|PEG|PEGDME|PVA|PVP|PVC|PCL|PVB|PDMS|PTMC|PDOL|PETEA|"
    r"TMC|PVdF|VdF|VDF|HFP|COFs?|MOFs?|[CGSHQ]PEs?|QSSEs?)(?![a-z])"
    r"|(?i:poly\w*|\bgels?\b|chitosan|cellulose|gelatin|starch|elastomer|membranes?\b|separators?\b|fillers?\b|composites?\b|hybrid|quasi-?solid|ionogels?)")
_SOLID = re.compile(r"(?i)\b(?:all-?)?solids?(?:-state)?\b|\bamorphous\b|\bceramics?\b|\bcrystal\w*|"
                     r"\bglass\w*|\bpellets?\b|\bgarnets?\b|\bSSEs?\b|\bLLZ\w*|\bNASICON\b")
_LIKENED = re.compile(r"(?i)\b(?:compar(?:ed|able|ison)\s+(?:to|with)|similar\s+to|close\s+to|than|unlike|versus|vs\.?|in\s+contrast\s+(?:to|with)|"
                      r"replac\w+|instead\s+of|like|approach\w*|rival\w*|exceed\w*|surpass\w*|as\s+high\s+as)\s+(?:(?:that|those)\s+of\s+|the\s+|a\s+|an\s+|some\s+)*"
                      r"(?:\w+\s+)?$")
_IN_IT = re.compile(r"(?i)\b(?:without|no|absence|free|measured|tested|immersed|impregnated|infiltrated|soaked|loaded|doped|"
                    r"filled|stored|cycled|cells?|batter(?:y|ies)|electrodes?|with|using|used)\s+"
                    r"(?:\w+\s+)?(?:in|with|of|using)?\s*(?:a\s+|an\s+|the\s+)?$")
_OPENED = re.compile(r"[^.;()]{0,25}[(\[]\s*(?:[σκ]\w*\s*[=≈~]\s*)?[~≈∼]?\s*")
_DIFFUSION = re.compile(r"\s*\)?\s*(?:c|m|μ|µ|n)?m\s?\^?[2²]")
_OF_ANOTHER = re.compile(r"(?i)\s*(?:at\s[^.;,()]{2,20}\s)?(?:in|for|of)\s+(?:the\s+|a\s+|an\s+)?")
_OF = re.compile(r"(?i)\b(?:conductivit\w+|diffusi\w+|diffusion\s+coefficients?|activation\s+energ\w+|values?)\s+"
                 r"(?:\w+\s+){0,4}?(?:of|for|in)\s+(?:the\s+|a\s+|an\s+)?$")
_HAS = re.compile(r"(?i)\s*(?:\([^)]{1,40}\)\s*)?(?:(?:liquid\s+)?electrolytes?\s+|solutions?\s+|systems?\s+|mixtures?\s+)?(?:\w+ly\s+|can\s+|also\s+)?"
                  r"(?:has|have|had|exhibit\w*|show\w*|deliver\w*|display\w*|possess\w*|reach\w*|achiev\w*|provid\w*|offer\w*|present\w*|with|is|are|at|=|:)\b")
_FOR = re.compile(r"(?i)[^.;,\d]{0,12}\b(?:for|in|of)\s+(?:both\s+|the\s+|a\s+|an\s+)?$")
_RESPECTIVELY = re.compile(r"(?i)\brespectively\b")
_VERSUS = re.compile(r"(?i)\s*\)?\s*(?:vs\.?|versus)\s*[~≈]?\s*\d")  # "(10.5 vs. 8.1 mS/cm)": of two
_ENDS = re.compile(r"[.;]\s|(?i:,?\s(?:whereas|while|but|however)\s)")
_LONGEST = 80  # of a name: a longer one is cut at a word


def _clause(sentence: str, span: Span) -> Span:
    """The part of a sentence a value stands in."""
    return (max((m.end() for m in _ENDS.finditer(sentence, 0, span[0])), default=0),
            min((m.start() for m in _ENDS.finditer(sentence, span[1])), default=len(sentence)))


@lru_cache(maxsize=256)  # each value of a sentence asks it again
def _liquids(sentence: str) -> Tuple["re.Match[str]", ...]:
    return tuple(_NAME.finditer(sentence))


def _named(sentence: str) -> List["re.Match[str]"]:
    found = list(_liquids(sentence))
    if _DISSOLVED.search(sentence):
        found += [m for m in _ALONE.finditer(sentence) if not any(f.start() < m.end() and m.start() < f.end() for f in found)]
    return sorted(found, key=lambda m: m.start())


def parts(sentence: str, mentions: Sequence[Dict[str, Any]]) -> Set[int]:
    """The mentions (by index) that are a part of a liquid electrolyte the sentence describes: the ZnSO4 of "2 M ZnSO4", the
    AlCl3 of "AlCl3/[EMIM]Cl". What is measured is the liquid."""
    spans = [m.span() for m in _liquids(sentence) if not m.group("kind")] if mentions else []
    return {j for j, m in enumerate(mentions) if any(a <= m["start"] and m["end"] <= b for a, b in spans)}


def subject(sentence: str, span: Span, mentions: Sequence[Dict[str, Any]] = ()) -> bool:
    """Whether a value (its number at `span`) is given for a liquid electrolyte in so many words: "the conductivity of 1 M LiPF6
    in EC/DMC is ...", "[EMIM][TFSI] exhibits ...", "liquid electrolytes (10 mS/cm)". A diffusion coefficient in an electrolyte is as
    often that of the electrode cycled in it, so it never is."""
    number = re.match(r"[^A-Za-zμµ]*", sentence[span[0]:])
    after = span[0] + number.end() if number else span[1]
    rest = _unit_off(sentence[after:])
    another = _OF_ANOTHER.match(rest)
    if _DIFFUSION.match(sentence, after) or (another and any(
            re.fullmatch(r"[A-Za-z\s-]{0,45}", sentence[len(sentence) - len(rest) + another.end():m["start"]])
            for m in mentions if m["start"] >= len(sentence) - len(rest) + another.end())):  # "12 mS/cm in Li10GeP2S12"
        return False
    start, _ = _clause(sentence, span)
    for m in _named(sentence):
        if m.start() < start or m.end() > span[0]:
            continue
        between = sentence[m.end():span[0]]
        if _POLYMER.search(sentence, start, span[0]) or _SOLID.search(between) or any(m.end() <= x["start"] < span[0] for x in mentions):
            continue
        left = sentence[start:m.start()]
        if _OPENED.fullmatch(between) or (not _LIKENED.search(left) and not _IN_IT.search(left) and (
                _OF.search(left) or _HAS.match(between)) and not any(start <= x["start"] < m.start() for x in mentions)):
            return True
    return False


def name(sentence: str, span: Span) -> str:
    """The liquid electrolyte a value of no formula is of, as the sentence writes it; "" when it names none, or something else
    too that the value may be of."""
    start, end = _clause(sentence, span)
    if _POLYMER.search(sentence, start, end):
        return ""
    best, liquids = "", [m for m in _named(sentence) if start <= m.start() < end]
    if _VERSUS.match(sentence, span[1]) or (len(liquids) > 1 and _RESPECTIVELY.search(sentence, span[1])):
        return ""
    for m in liquids:
        if m.end() <= span[0]:
            between = sentence[m.end():span[0]]
            left = sentence[start:m.start()]
            if _SOLID.search(between) or ((_LIKENED.search(left) or _IN_IT.search(left)) and not _OPENED.fullmatch(between)):
                best = ""
            elif not _SOLID.search(left) or _OPENED.fullmatch(between) or _LIKENED.search(left):
                best = m.group()
        elif m.start() >= span[1] and _FOR.fullmatch(_unit_off(sentence[span[1]:m.start()])):
            best = m.group()
            break
    best = re.sub(r"\s+", " ", best).strip(" ,(")
    best += ")" * (best.count("(") - best.count(")"))
    return best if len(best) <= _LONGEST else best[:_LONGEST].rsplit(" ", 1)[0] + "…"


def _unit_off(text: str) -> str:
    """What follows a value, without its unit: " mS cm−1 at 25 °C for " → " for "."""
    text = re.sub(r"^\s*(?:[mμµ]?S\s?(?:/|·|∙|⋅)?\s?c?m(?:\s?[−–-]\s?1)?|c?m\s?2\s?(?:/\s?s|s\s?[−–-]\s?1)|[mk]?eV|kJ\s?/?\s?mol(?:\s?[−–-]\s?1)?)", "", text)
    return re.sub(r"\s*\(?\s*at\s+(?:\d+\s?(?:°\s?C|◦\s?C|ºC|K)|room\s+temperature|RT|ambient\s+temperature)\s*\)?", "", text)
