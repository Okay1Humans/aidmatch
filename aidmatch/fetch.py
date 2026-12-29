"""Download a page politely and describe what happened, without guessing."""
import ipaddress, re, socket, time, warnings
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; AidMatchVerify/1.0; link checker)"}
MAX_BYTES = 3_000_000
MAX_SECONDS = 25
MISSING = re.compile(r"\b(404|page not found|page (?:cannot|can't|could not) be found|resource not found|content not found)\b", re.I)


@dataclass
class Page:
    status: str            # ok, moved, broken, blocked, unreadable, no_answer, invalid
    code: int | None = None
    final_url: str = ""
    text: str = ""
    detail: str = ""


def is_public(url):
    """Refuse addresses inside a private network, so an uploaded list can't probe one."""
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    for attempt in (1, 2):
        try:
            port = parts.port or (443 if parts.scheme == "https" else 80)
            infos = socket.getaddrinfo(parts.hostname, port, type=socket.SOCK_STREAM)
            break
        except (socket.gaierror, ValueError, UnicodeError):
            if attempt == 2:
                return None                           # name does not exist, asked twice
            time.sleep(1)
    return all(ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos)


def page_text(html):
    soup = BeautifulSoup(html, "lxml")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "nav", "header", "footer", "noscript"]):
        tag.decompose()
    body = soup.find("main") or soup.body or soup
    # Zero-width characters sit inside some official dollar amounts.
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", body.get_text(" "))
    return title, re.sub(r"\s+", " ", text).strip()


def _key(url):
    p = urlsplit(url if "://" in url else "https://" + url)
    host = (p.hostname or "").removeprefix("www.")
    return host, re.sub(r"(/index)?(\.html?)?/*$", "", p.path)


def fetch(url, allow_private=False, session=None):
    url = (url or "").strip()
    if "://" not in url:
        url = "https://" + url
    start, current = time.monotonic(), url
    get = (session or requests).get
    try:
        for _ in range(8):
            if not allow_private:
                public = is_public(current)
                if public is None:
                    return Page("broken", final_url=current, detail="The website name does not exist.")
                if not public:
                    return Page("invalid", final_url=current, detail="Not a public web address.")
            r = get(current, headers=HEADERS, timeout=(6, 15), allow_redirects=False, stream=True)
            if r.is_redirect:
                current = urljoin(current, r.headers["Location"])
                r.close()
                continue
            break
        else:
            return Page("broken", final_url=current, detail="The link redirects in a loop.")
        chunks, size = [], 0
        for chunk in r.iter_content(65536):
            chunks.append(chunk); size += len(chunk)
            if size > MAX_BYTES or time.monotonic() - start > MAX_SECONDS:
                break
        r.close()
    except requests.exceptions.SSLError:
        return Page("no_answer", final_url=current, detail="The secure connection failed.")
    except (requests.RequestException, ValueError) as e:
        return Page("no_answer", final_url=current, detail=f"No answer ({type(e).__name__}).")

    code = r.status_code
    if code in (404, 410):
        return Page("broken", code, current, detail=f"Page not found (error {code}).")
    if code in (401, 403, 429):
        return Page("blocked", code, current, detail="The site refuses automated checks. Open it by hand.")
    if code >= 400:
        return Page("no_answer", code, current, detail=f"The site returned error {code}.")
    if "html" not in r.headers.get("Content-Type", "html").lower():
        return Page("unreadable", code, current, detail="The link opens a file, so its text was not read.")
    raw = b"".join(chunks)
    title, text = page_text(raw)
    if MISSING.search(title) or (len(text) < 400 and MISSING.search(text)):
        return Page("broken", code, current, text, "The page says it was not found.")
    if _key(url)[1] and not _key(current)[1] and not urlsplit(current).query:
        return Page("broken", code, current, text, "The link now lands on the site's home page.")
    if len(text) < 200:
        return Page("unreadable", code, current, text, "The page needs a full browser, so its text was not read.")
    if _key(url) != _key(current):
        return Page("moved", code, current, text, "The link still works but the page has a new address.")
    return Page("ok", code, current, text)
