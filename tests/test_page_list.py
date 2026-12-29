from aidmatch.page_list import extract


def test_extract_keeps_outside_links_with_useful_names():
    html = """<nav><a href="https://menu.org">Menu</a></nav><main>
      <a href="https://a.org/x#top">Food help</a> <a href="https://a.org/x">Again</a>
      <a href="https://www.b.org/">Learn More</a> <a href="/about">Us</a>
      <a href="https://facebook.com/c">Facebook</a> <a href="mailto:x@y.org">Mail</a></main>"""
    t = extract(html, "https://www.host.org/resources")
    assert t.values.tolist() == [["Food help", "https://a.org/x"], ["b.org", "https://www.b.org/"]]
