"""Keep CAD identifiers out of translation requests."""
from pathlib import Path
import re
from collections import Counter

_BUILTIN = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    r"(?i:GB(?:/T)?|JB/T|DL/T|NB/T|IEC|IEEE|ISO|DIN|EN|ASTM|ASME|ANSI|UL|JIS)"
    r"(?:[ ]+(?:IEC|EN|ISO|Std\.?))?[ ]*[A-Z]{0,3}[ ]*\d+(?:[./:-]\d+)*(?:[A-Z]+)?(?:[ ]+-[ ]+\d{4})?"
    r"|(?:ASME|ANSI|ASTM) [A-Z]+(?: [A-Z]+)* [IVX]+"
    r"|BIL\s*\d+(?:\s*kV)?|(?:[YyDdZz][Nn]?){2,}\d+"
    r"|(?:ONAN|ONAF|OFAF|ODAF|KNAN)(?:/(?:ONAN|ONAF|OFAF|ODAF|KNAN))+"
    r"|ONAN|ONAF|OFAF|ODAF|KNAN|ODWF|OFWF|WTI|OTI|PRD|PRV|OLTC|DETC"
    r"|(?:\d+-)?[ØøΦφ⌀]\s*\d+(?:\.\d+)?(?:±\d+(?:\.\d+)?)?"
    r"|(?=[A-Za-z0-9-]*\d)[A-Za-z0-9]+(?:[-.:/×±][A-Za-z0-9]+)*#?"
    r")(?![A-Za-z0-9])"
)


_CAD_TOGGLE = re.compile(r"%%[UuOoKk]")
_UNIT_SUPER = {
    "m2": ("m²", "㎡"),
    "m3": ("m³", "㎥"),
    "mm2": ("mm²",),
    "mm3": ("mm³",),
    "cm2": ("cm²",),
    "cm3": ("cm³",),
    "km2": ("km²",),
}
_HYPHEN_COUNT = re.compile(
    r"^(\d+(?:\.\d+)?)-(?:hours?|days?|mins?|minutes?|secs?|seconds?|years?|months?|weeks?|"
    r"phases?|poles?|wires?|ways?|cores?|steps?|stages?|layers?|levels?|sides?|lines?|points?|"
    r"inch(?:es)?|foot|feet|met(?:er|re)s?|volts?|amps?|watts?|cycles?|speeds?|tiers?|pieces?)$",
    re.IGNORECASE,
)


def _strip_cad_toggles(text):
    return _CAD_TOGGLE.sub(lambda m: " " * len(m[0]), text)


def _number_count(number, text):
    return len(re.findall(rf"(?<!\d){re.escape(number)}(?!\d)", text))


class Protection:
    def __init__(self, enabled=True, patterns=(), files=()):
        rules = list(patterns)
        for file in files:
            for line in Path(file).read_text(encoding="utf-8-sig").splitlines():
                term = line.strip()
                if term and not term.startswith("#"):
                    rules.append(re.escape(term[8:]) if term.startswith("literal:") else term)
        self.enabled = enabled
        self.rules = [re.compile(rule) for rule in rules]
        if enabled:
            self.rules.append(_BUILTIN)

    def whole(self, text):
        from backend.drawings import looks_like_person_name
        text = text.strip()
        clean = _strip_cad_toggles(text).strip()
        return (any(rule.fullmatch(clean) for rule in self.rules)
                or self.enabled and looks_like_person_name(text))

    def spans(self, text):
        clean = _strip_cad_toggles(text)
        end = 0
        start = None
        matches = sorted(m.span() for rule in self.rules for m in rule.finditer(clean) if m[0])
        for left, right in matches:
            if start is None or left >= end:
                if start is not None:
                    yield start, end
                start = left
            end = max(end, right)
        if start is not None:
            yield start, end

    def tokens(self, text):
        return [text[a:b] for a, b in self.spans(text)]

    def translate(self, text, fn, *, space=True):
        def fragment(part):
            core = part.strip()
            if not core or not any(c.isalpha() for c in core):
                return part
            return part.replace(core, fn(core), 1)

        pieces = []
        last = 0
        for start, stop in self.spans(text):
            pieces.append(fragment(text[last:start]))
            pieces.append(text[start:stop])
            last = stop
        pieces.append(fragment(text[last:]))
        if space:
            for i in range(1, len(pieces)):
                if re.search(r"[A-Za-z0-9]$", pieces[i - 1]) and re.match(r"[A-Za-z0-9]", pieces[i]):
                    pieces[i] = " " + pieces[i]
        return "".join(pieces)

    def check(self, source, target):
        clean_target = _strip_cad_toggles(target)
        actual = Counter(self.tokens(target))
        for token, count in Counter(self.tokens(source)).items():
            if actual[token] >= count:
                continue
            if token.isdigit() and _number_count(token, clean_target) >= count:
                continue
            super_alts = _UNIT_SUPER.get(token.lower())
            if super_alts and sum(clean_target.lower().count(alt) for alt in super_alts) + actual[token] >= count:
                continue
            hyphen = _HYPHEN_COUNT.match(token)
            if hyphen and _number_count(hyphen.group(1), clean_target) >= count:
                continue
            raise ValueError(f"Missing protected token {token!r} in translation of {source!r}")


DEFAULT = Protection()
