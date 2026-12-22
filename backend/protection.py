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
        return (any(rule.fullmatch(text) for rule in self.rules)
                or self.enabled and looks_like_person_name(text))

    def spans(self, text):
        end = 0
        start = None
        matches = sorted(m.span() for rule in self.rules for m in rule.finditer(text) if m[0])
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
        actual = Counter(self.tokens(target))
        for token, count in Counter(self.tokens(source)).items():
            if actual[token] < count:
                raise ValueError(f"Missing protected token {token!r} in translation of {source!r}")


DEFAULT = Protection()
