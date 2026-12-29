"""Is each state's public WIC page showing this year's income limits?

Starts from USDA's own directory, follows WIC links on each state's site, and looks for the exact
dollar amounts that belong to each guideline year. Run: python -m aidmatch.states"""
import io, json, logging, math, re, sys, time, warnings
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning
from pypdf import PdfReader

from .fetch import HEADERS, page_text
from .monitor import ROOT

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
logging.getLogger("pypdf").setLevel(logging.CRITICAL)
OUT = ROOT / "data" / "states"
DIRECTORY = "https://www.fna.usda.gov/wic/program-contacts"
# HHS poverty guideline: (one person, each added person) by year. Alaska and Hawaii have their own.
POVERTY = {"": {2026: (15960, 5680), 2025: (15650, 5500), 2024: (15060, 5380), 2023: (14580, 5140)},
           "AK": {2026: (19950, 7100), 2025: (19550, 6880), 2024: (18810, 6730), 2023: (18210, 6430)},
           "HI": {2026: (18360, 6530), 2025: (17990, 6330), 2024: (17310, 6190), 2023: (16770, 5910)}}
STATES = "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split()
MAX_PAGES, MAX_SECONDS = 16, 50
TRIBAL = re.compile(r"-nsn\.gov|itcaonline", re.I)      # separate agencies with their own pages
SOCIAL = re.compile(r"facebook|instagram|twitter|//x\.com|youtube|linkedin|flickr|tiktok|usda\.gov|whitehouse|usa\.gov|govdelivery|google|apple\.com", re.I)


def signatures(state, year):
    """The yearly and monthly WIC limits for households of 1 to 6: 185% of poverty, rounded up."""
    first, extra = POVERTY.get(state, POVERTY[""])[year]
    yearly = [math.ceil(round(1.85 * (first + extra * i), 6)) for i in range(6)]
    monthly = [math.ceil(round(1.85 * (first + extra * i) / 12, 6)) for i in range(6)]
    return set(yearly) | set(monthly)


def years_shown(text, state):
    """{year: how many of its limits appear}. Amounts shared by two years are not counted."""
    seen = {int(n.replace(",", "")) for n in re.findall(r"(?<![\d,.])\d{1,3}(?:,\d{3})+(?![\d,])|(?<![\d,.])\d{4,6}(?![\d,])", text)}
    years = POVERTY[""]
    sig = {y: signatures(state, y) for y in years}
    return {y: len(seen & (sig[y] - set().union(*(sig[o] for o in years if o != y)))) for y in years}


def judge(pages, year=2026, need=3):
    """pages: [(url, {year: hits})]. Returns (result, year shown, url)."""
    new = [p for p in pages if p[1][year] >= need]
    old = [(y, u) for u, h in pages if h[year] < need for y in h if y != year and h[y] >= need]
    if new and old:
        return "mixed", max(old)[0], max(old)[1]
    if new:
        return "current", year, new[0][0]
    if old:
        return "out of date", max(old)[0], max(old)[1]
    return "not found", None, ""


def _get(url, session):
    r = session.get(url, headers=HEADERS, timeout=(5, 10), stream=True)
    raw = b""
    for c in r.iter_content(65536):
        raw += c
        if len(raw) > 6_000_000:
            break
    return r, raw


def score(label, url):
    s = (label + " " + urlsplit(url).path).lower()
    if not re.search(r"wic|income|eligib|qualif|guideline|women", s):
        return 0
    return 5 * bool(re.search(r"income", s)) + 3 * bool(re.search(r"eligib|qualif", s)) + 2 * bool(re.search(r"guideline", s)) \
        + 2 * ("wic" in s) + bool(re.search(r"apply", s)) - 4 * bool(re.search(r"vendor|retail|grocer|recipe|spanish|espanol|staff|news|snap|medicaid", s))


def check_state(state, start_urls):
    session, began, robots = requests.Session(), time.monotonic(), {}
    queue, done, pages, errors, came_from = [(20, u) for u in start_urls], set(), [], 0, {}
    allowed = {".".join((urlsplit(u).hostname or "").split(".")[-2:]) for u in start_urls}
    while queue and len(done) < MAX_PAGES and time.monotonic() - began < MAX_SECONDS:
        queue.sort(key=lambda x: -x[0])
        _, url = queue.pop(0)
        url = url.split("#")[0]
        if url in done:
            continue
        done.add(url)
        p = urlsplit(url)
        try:
            if p.netloc not in robots:
                rp = RobotFileParser()
                r = session.get(f"{p.scheme}://{p.netloc}/robots.txt", headers=HEADERS, timeout=(5, 8))
                rp.parse(r.text.splitlines() if r.ok and "html" not in r.headers.get("Content-Type", "") else [])
                robots[p.netloc] = rp
            if not robots[p.netloc].can_fetch("AidMatchVerify", url):
                continue
            r, raw = _get(url, session)
            if r.status_code != 200:
                errors += 1
                continue
            if raw[:5] == b"%PDF-":
                text = " ".join((pg.extract_text() or "") for pg in PdfReader(io.BytesIO(raw)).pages[:8])
                links = []
            else:
                text = page_text(raw)[1]
                soup = BeautifulSoup(raw, "lxml")
                links = [(a.get_text(" ", strip=True), urljoin(r.url, a["href"])) for a in soup.find_all("a", href=True)]
        except Exception:
            errors += 1
            continue
        hits = years_shown(text, state)
        pages.append((r.url, hits))
        came_from.setdefault(r.url, came_from.get(url, ""))
        for label, link in links:
            host = urlsplit(link).hostname or ""
            if link.startswith("http") and ".".join(host.split(".")[-2:]) in allowed and link.split("#")[0] not in done:
                if (s := score(label, link)) > 1:
                    queue.append((s, link))
                    came_from.setdefault(link.split("#")[0], r.url)
    result, year, where = judge(pages)
    if result == "not found" and not pages:
        result = "blocked"
    return {"state": state, "result": result, "linked_from": came_from.get(where, ""), "limits_year": year, "url": where, "pages_read": len(pages), "errors": errors,
            "start": start_urls[0] if start_urls else ""}


def directory():
    html = requests.get(DIRECTORY, headers=HEADERS, timeout=20).text
    found = {}
    for a in BeautifulSoup(html, "lxml").find_all("a", href=True):
        if (label := a.get_text(strip=True)) in STATES and label not in found:
            found[label] = urljoin(DIRECTORY, a["href"])

    def websites(item):
        state, url = item
        r = requests.get(url, headers=HEADERS, timeout=25)
        main = BeautifulSoup(r.text, "lxml").find("main") or BeautifulSoup(r.text, "lxml")
        links = [(a.get_text(" ", strip=True), a["href"].strip()) for a in main.find_all("a", href=True)]
        return state, list(dict.fromkeys(u for t, u in links if u.startswith("http") and not SOCIAL.search(u)))
    with ThreadPoolExecutor(6) as pool:
        return dict(pool.map(websites, found.items()))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sites = directory()
    (OUT / "directory.json").write_text(json.dumps(sites, indent=1))
    # Main WIC pages added by hand where USDA's entry only leads to an application form.
    extra = pd.read_csv(OUT / "extra_starts.csv").groupby("state").url.apply(list).to_dict()
    before = OUT / "wic_states_auto.csv"              # start from last time's page, so a slow site isn't lost
    known = pd.read_csv(before).dropna(subset=["url"]).groupby("state").url.apply(list).to_dict() if before.exists() else {}
    sites = {s: list(dict.fromkeys(known.get(s, []) + extra.get(s, []) + [u for u in sites.get(s, []) if not TRIBAL.search(u)])) for s in STATES}
    with ThreadPoolExecutor(17) as pool:
        rows = list(pool.map(lambda s: check_state(s, sites.get(s, [])), STATES))
    table = pd.DataFrame(rows)
    table.to_csv(OUT / "wic_states_auto.csv", index=False)
    return table


if __name__ == "__main__":
    t = main()
    print(t.result.value_counts().to_string())
    print(t.drop(columns=["errors"]).to_string(index=False, max_colwidth=95))
