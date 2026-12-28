"""SPICE/Spectre numbers and human-readable engineering notation."""
import re

_SPICE = {"t": 1e12, "g": 1e9, "meg": 1e6, "x": 1e6, "k": 1e3, "m": 1e-3, "mil": 25.4e-6,
          "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
# Spectre and ADE are case sensitive: M is mega, m is milli.
_SI = {"T": 1e12, "G": 1e9, "M": 1e6, "K": 1e3, "k": 1e3, "%": 1e-2, "m": 1e-3, "u": 1e-6,
       "\u00b5": 1e-6, "\u03bc": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15, "a": 1e-18}
_NUM = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*(\S*)\s*$")


_UNIT = r"(?:Hz|V|A|s|sec|F|H|Ohms?|\u03a9|W|S|C|K|dB\w*|deg\w*|rad|bits?|LSB|%|VAR)?"
_SI_SUFFIX = re.compile(r"^([TGMKkmu\u00b5\u03bcnpfa])?" + _UNIT + r"(?:/\S+|\^\S+)?$")
_PLAIN_UNIT = re.compile(r"^(?:Hz|V|A|s|sec|F|H|Ohms?|\u03a9|W|S|C|dB\w*|deg\w*|rad|bits?|LSB|%)(?:/\S+)?$")
_SPICE_SUFFIX = re.compile(r"^(t|g|meg|x|k|mil|m|u|n|p|f|a)?(?:ohms?|v|a|f|h|s|hz|m)?$")


def spice(text):
    """'12.5f' -> 1.25e-14, SPICE rules (case-insensitive, 'meg' is mega). None if not a number."""
    m = _NUM.match(text)
    if not m:
        return None
    suffix = _SPICE_SUFFIX.match(m.group(2).lower())
    if not suffix:
        return None
    return float(m.group(1)) * _SPICE.get(suffix.group(1), 1.0)


def si(text):
    """'63.2m', '1.2 MHz', '45 dB' -> float, case-sensitive prefixes. None if not a number."""
    m = _NUM.match(text)
    if not m:
        return None
    value, suffix = float(m.group(1)), m.group(2)
    # "1 F" is a farad and "1f" is femto; a lone prefix letter wins over a unit, as in ADE.
    if not suffix or (_PLAIN_UNIT.match(suffix) and suffix not in _SI):
        return value
    m = _SI_SUFFIX.match(suffix)
    return value * _SI[m.group(1)] if m and m.group(1) else None


def eng(value, unit="", digits=4):
    """1.25e-14, 'F' -> '12.5 fF'."""
    if value is None:
        return "-"
    if value != value:
        return "nan"
    if value in (float("inf"), float("-inf")):
        return "open" if value > 0 else "-inf"
    if value == 0:
        return ("0 " + unit).strip()
    mag = abs(value)
    for scale, prefix in ((1e12, "T"), (1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"),
                          (1e-6, "u"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f"), (1e-18, "a")):
        if mag >= scale * 0.99995:
            break
    text = "%.*g" % (digits, value / scale)
    if "e" in text:
        text = "%.0f" % (value / scale) if mag >= 1 else "%.3g" % (value / scale)
    return (text + " " + prefix + unit).strip()
