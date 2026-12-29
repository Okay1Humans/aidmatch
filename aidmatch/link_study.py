"""How often are links broken on public help pages in Pennsylvania?

1. `python -m aidmatch.link_study find`   finds resource pages on the groups' sites
2. `python -m aidmatch.link_study check`  checks every outside link on those pages"""
import re, sys, time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup

from .fetch import HEADERS, _key, fetch
from .monitor import ROOT
from .page_list import extract

OUT = ROOT / "data" / "links"
WORDS = re.compile(r"resource|get.?help|find.?help|need.?help|helpful|links|utility|benefit|assistance|basic.?need|referral", re.I)
NOT = re.compile(r"donat|event|news|blog|career|job|volunteer|media|press|employee|vendor|\.(pdf|docx?|jpg|png)|mailto|human-resources|login|privacy", re.I)
MIN_LINKS = 8


def find_pages(home, limit=9, seconds=45):
    """Pages on one site that list at least MIN_LINKS outside links."""
    began, session = time.monotonic(), requests.Session()
    get = lambda u: session.get(u, headers=HEADERS, timeout=(5, 10))
    try:
        r = get(home)
        if r.status_code != 200:
            return []
        p = urlsplit(r.url)
        rb = get(f"{p.scheme}://{p.netloc}/robots.txt")
        rules = RobotFileParser()
        rules.parse(rb.text.splitlines() if rb.ok and "html" not in rb.headers.get("Content-Type", "") else [])
        host = p.netloc.removeprefix("www.")
        todo, seen, found = [], set(), {}

        def collect(resp):
            for a in BeautifulSoup(resp.text, "lxml").find_all("a", href=True):
                u = urljoin(resp.url, a["href"]).split("#")[0]
                if host in urlsplit(u).netloc and WORDS.search(a.get_text(" ") + " " + urlsplit(u).path) and not NOT.search(u) and u not in seen:
                    seen.add(u)
                    todo.append(u)
        collect(r)
        n = 0
        while todo and n < limit and time.monotonic() - began < seconds:
            u = todo.pop(0)
            if not rules.can_fetch("AidMatchVerify", u):
                continue
            n += 1
            try:
                q = get(u)
            except requests.RequestException:
                continue
            if q.status_code == 200 and "html" in q.headers.get("Content-Type", ""):
                t = extract(q.text, q.url)
                if len(t) >= MIN_LINKS:
                    found[_key(q.url)] = [(host, q.url, a, b) for a, b in t.values]
                collect(q)
        return [row for rows in found.values() for row in rows]
    except Exception:
        return []


def find():
    homes = (OUT / "groups.txt").read_text().split()
    with ThreadPoolExecutor(24) as pool:
        rows = [r for part in pool.map(find_pages, homes) for r in part]
    t = pd.DataFrame(rows, columns=["group", "page", "name", "url"])
    # A menu link repeated on many of one site's pages counts once.
    t = t.drop_duplicates(["group", "url"])
    t.to_csv(OUT / "links.csv", index=False)
    print(f"{len(homes)} sites tried, {t.group.nunique()} with resource pages, {t.page.nunique()} pages, {len(t)} links, {t.url.nunique()} different addresses")
    return t


def check(part=0, parts=1):
    """Checks one slice of the addresses, so slices can run side by side. Spreads out requests to one site."""
    urls = sorted(pd.read_csv(OUT / "links.csv").url.unique(), key=lambda u: hash_order(u))[part::parts]
    with ThreadPoolExecutor(20) as pool:
        pages = list(pool.map(fetch, urls))
    pd.DataFrame([(u, p.status, p.code, p.final_url, p.detail) for u, p in zip(urls, pages)],
                 columns=["url", "status", "code", "final_url", "detail"]).to_csv(OUT / f"checked_{part}.csv", index=False)


def hash_order(u):
    import hashlib
    return hashlib.md5(u.encode()).hexdigest()


def summarize(draws=4000, seed=1):
    """Share of broken links, with an interval that resamples whole groups, because one group's links rise and fall together."""
    links = pd.read_csv(OUT / "links.csv")
    status = pd.concat([pd.read_csv(f) for f in sorted(OUT.glob("checked_*.csv"))]).drop_duplicates("url")
    d = links.merge(status, on="url")
    confirmed = OUT / "confirmed.csv"
    if confirmed.exists():                            # links a person or browser showed to be working after all
        c = pd.read_csv(confirmed)
        d.loc[d.url.isin(c[c.browser == "works"].url), "status"] = "ok"
    d = d[d.status.isin(["ok", "moved", "unreadable", "broken"])]
    by = d.assign(b=d.status == "broken").groupby("group").b.agg(["sum", "count"])
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(by), (draws, len(by)))
    s, n = by["sum"].to_numpy(), by["count"].to_numpy()
    boot = s[pick].sum(1) / n[pick].sum(1)
    return {"groups": len(by), "pages": int(d.page.nunique()), "links_checked": int(len(d)), "links_seen": int(len(links)),
            "broken": int(s.sum()), "share": s.sum() / n.sum(), "low": float(np.quantile(boot, .025)), "high": float(np.quantile(boot, .975)),
            "groups_with_broken": int((s > 0).sum())}, d


def wilson(k, n, z=1.96):
    """95% interval for a share, which stays sensible for small samples."""
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return float(mid - half), float(mid + half)


def save_summary():
    """Writes the totals only. Which group had which broken link stays private."""
    import json
    s, d = summarize()
    c = pd.read_csv(OUT / "confirmed.csv")
    flagged = c[(c.aidmatch == "broken") & (c.browser != "could not tell")]
    fine = c[c.aidmatch == "works"]
    k, n = int((flagged.browser == "broken").sum()), len(flagged)
    by = d.assign(b=d.status == "broken").groupby("group").b.agg(["sum", "count"])
    worst = by["sum"].idxmax()
    rest = by.drop(worst)
    s |= {"share": float(s["share"]), "share_without_worst_group": float(rest["sum"].sum() / rest["count"].sum()),
          "median_group_share": float((by["sum"] / by["count"]).median()),
          "flagged_tested": n, "flagged_confirmed": k, "confirmed_interval": wilson(k, n),
          "fine_tested": len(fine), "fine_confirmed": int((fine.browser == "works").sum()),
          "groups_tried": len((OUT / "groups.txt").read_text().split())}
    (OUT / "summary.json").write_text(json.dumps(s, indent=1))
    return s


if __name__ == "__main__":
    if sys.argv[1] == "find":
        find()
    elif sys.argv[1] == "check":
        check(*map(int, sys.argv[2:4]))
    else:
        print(save_summary())
