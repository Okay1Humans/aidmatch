"""Read dates and income limits out of page text, and check them against each other."""
import difflib, math, re
from datetime import date

MONTHS = {m: i for i, m in enumerate(
    "january february march april may june july august september october november december".split(), 1)}
_M = r"(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sept|Sep|Oct|Nov|Dec)\.?"
_D = _M + r"\s+(\d{1,2}),?\s+(\d{4})"
WINDOW = re.compile(_D + r"\s*,?\s*(?:-|–|—|to|through|until)\s*" + _D, re.I)
DEADLINE = re.compile(r"(?:due by|due|deadline(?: is)?|apply by|closes(?: on)?)\s*:?\s*" + _D, re.I)


def _date(m, d, y):
    month = next(v for k, v in MONTHS.items() if k.startswith(m.lower()[:3]))
    try:
        return date(int(y), month, int(d))
    except ValueError:
        return None


def windows(text):
    """Every 'July 1, 2025 - June 30, 2026' style range as (start, end, quoted text)."""
    out = []
    for m in WINDOW.finditer(text):
        a, b = _date(*m.group(1, 2, 3)), _date(*m.group(4, 5, 6))
        if a and b and a < b:
            out.append((a, b, m.group(0)))
    return out


def expired_window(text, today):
    """The latest date range on the page, if even that one is over."""
    w = windows(text)
    if not w:
        return None
    latest = max(w, key=lambda x: x[1])
    return latest if latest[1] < today else None


def expired_deadline(text, today):
    found = [(d, m.group(0)) for m in DEADLINE.finditer(text) if (d := _date(*m.group(1, 2, 3)))]
    if not found:
        return None
    latest = max(found)
    return latest if latest[0] < today else None


def _money(s):
    return [float(x.replace(",", "")) for x in re.findall(r"\$\s?([\d,]*\d(?:\.\d\d)?)", s)]


def _section(text, start, end):
    m = re.search(start + r"(.*?)" + end, text, re.I | re.S)
    return m.group(1) if m else ""


def guideline_year(text):
    m = re.search(r"(\d{4}) POVERTY GUIDELINES FOR THE 48", text, re.I)
    return int(m.group(1)) if m else None


def guideline_years_in_force(program_id, today):
    """New guidelines come out each January, but each program switches to them on its own date."""
    y, m = today.year, today.month
    if program_id == "snap":                          # switches October 1
        return [y if m >= 10 else y - 1]
    if program_id == "wic":                           # switches July 1
        return [y if m >= 7 else y - 1]
    if m >= 11:                                       # LIHEAP: the new season opens in November
        return [y]
    return [y - 1] if m == 1 else [y, y - 1]          # either year can be posted in between


def read_poverty_guidelines(text):
    part = _section(text, r"48 CONTIGUOUS STATES AND THE DISTRICT OF COLUMBIA", r"For families/households")
    rows = re.findall(r"\b([1-8])\s+\$([\d,]+)", part)
    return {int(n): float(v.replace(",", "")) for n, v in rows}


def read_snap(text):
    v = _money(_section(text, r"Maximum Gross Monthly Income", r"How to apply"))
    return dict(enumerate(v[:8], 1))


def read_liheap(text):
    v = _money(_section(text, r"Income Limit(?!s)", r"For every additional"))
    return dict(enumerate(v[:8], 1))


def read_wic(text):
    rows = re.findall(r"\b([1-8])\s+\$([\d,]+)\s+\$([\d,]+)", _section(text, r"Monthly\s+Annual", r"For each additional"))
    return {int(n): float(a.replace(",", "")) for n, _, a in rows}


# How each program's limit should follow from the federal poverty guideline (g, per year).
LIMITS = {
    "snap": (read_snap, "month", lambda g: 2 * math.ceil(g / 12), "200% of the poverty guideline, per month"),
    "liheap": (read_liheap, "year", lambda g: 1.5 * g, "150% of the poverty guideline, per year"),
    "wic": (read_wic, "year", lambda g: math.ceil(round(1.85 * g, 6)), "185% of the poverty guideline, per year"),
}


def limit_mismatches(program_id, limits, guideline, tolerance=2.0):
    """Household sizes where the page's limit is not what the guideline implies."""
    formula = LIMITS[program_id][2]
    return [(n, limits[n], float(formula(guideline[n]))) for n in sorted(limits)
            if n in guideline and abs(limits[n] - formula(guideline[n])) > tolerance]


KEY = re.compile(r"\$\s?\d[\d,]*(?:\.\d+)?|\d+(?:\.\d+)?\s?(?:%|percent)|" + _M + r"\s+\d{1,2},?\s+\d{4}", re.I)


def compare_text(old, new):
    """('important'|'wording'|None, evidence). Important = a dollar amount, percent or date changed."""
    if old == new:
        return None, ""
    a, b = ([m.group(0) for m in KEY.finditer(t)] for t in (old, new))
    gone, added = [x for x in dict.fromkeys(a) if x not in b], [x for x in dict.fromkeys(b) if x not in a]
    if gone or added:
        return "important", f"Removed: {', '.join(gone[:8]) or 'none'}. Added: {', '.join(added[:8]) or 'none'}."
    ratio = difflib.SequenceMatcher(None, old.split(), new.split(), autojunk=False).ratio()
    return "wording", f"{ratio:.0%} of the words are the same."
