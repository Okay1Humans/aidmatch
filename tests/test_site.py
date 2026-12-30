import re

import pytest

from aidmatch.monitor import ROOT

SITE = ROOT / "site"
PAGES = {p.name: (SITE / p.name).read_text() for p in (SITE / "pages").glob("*.html")}


@pytest.mark.parametrize("name", sorted(PAGES))
def test_each_page_is_complete_and_its_links_work(name):
    page = PAGES[name]
    assert page.count("<h1") == 1 and page.count("<title>") == 1 and not re.search(r"\{(title|about|path|menu|body|next)\}", page)
    ids = re.findall(r'\bid="([^"]+)"', page)
    assert len(ids) == len(set(ids))
    for link in re.findall(r'(?:href|src)="([^":]+)"', page):
        file, _, spot = link.partition("#")
        file = "index.html" if file == "./" else file or name
        assert (SITE / file).exists(), link
        assert not spot or f'id="{spot}"' in PAGES[file], link


def test_every_chart_is_on_a_page():
    everything = "".join(PAGES.values())
    for spot in re.findall(r"if\(\$\('(\w+)'\)\)", (SITE / "app.js").read_text()) + re.findall(r"fill\('(\w+)'", (SITE / "app.js").read_text()):
        assert f'id="{spot}"' in everything, spot
