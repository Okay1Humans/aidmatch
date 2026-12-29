"""Turn a public resource page into a list AidMatch can check.
Usage: python -m aidmatch.page_list https://example.org/resources out.csv"""
import re, sys
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import pandas as pd
import requests
from bs4 import BeautifulSoup

from .fetch import HEADERS

SKIP = re.compile(r"facebook\.|instagram\.|twitter\.|//x\.com|linkedin\.|youtube\.|tiktok\.|bsky\.|addtoany|sharer", re.I)


VAGUE = re.compile(r"^(learn more|read more|more|click here|here|website|visit(?: website)?|link|details)\W*$", re.I)


def extract(html, base):
    """Outside links in the page's main content, one row per address."""
    soup = BeautifulSoup(html, "lxml")
    for t in soup(["nav", "header", "footer", "script", "style"]):
        t.decompose()
    host, rows = (urlsplit(base).hostname or "").removeprefix("www."), {}
    for a in (soup.find("main") or soup).find_all("a", href=True):
        url = urljoin(base, a["href"].strip()).split("#")[0]
        name = re.sub(r"\s+", " ", a.get_text(" ")).strip()
        if not name or VAGUE.match(name):             # "Learn more" says nothing, so use the site's address
            name = (urlsplit(url).hostname or "").removeprefix("www.")
        if url.startswith("http") and host not in (urlsplit(url).hostname or "") and not SKIP.search(url):
            rows.setdefault(url, name)
    return pd.DataFrame([(n, u) for u, n in rows.items()], columns=["Name", "Website"])


def from_page(url):
    p = urlsplit(url)
    robots = requests.get(f"{p.scheme}://{p.netloc}/robots.txt", headers=HEADERS, timeout=10)
    rules = RobotFileParser()
    rules.parse(robots.text.splitlines() if robots.ok else [])
    if not rules.can_fetch("AidMatchVerify", url):
        raise PermissionError("This site asks automated tools not to read that page.")
    r = requests.get(url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return extract(r.text, r.url)


if __name__ == "__main__":
    from_page(sys.argv[1]).to_csv(sys.argv[2], index=False)
