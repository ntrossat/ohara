from ohara import docs
from tests.conftest import URL

PAGE = """# Guide

![Banner](banner.png)

**Start here.** Read the [handbook](handbook.md), then run `make dev`.

More text.
"""


def test_public_page_has_its_title_description_and_link_preview(client, configure, data_dir):
    configure(private=False)
    (data_dir / "docs" / "guide.md").write_text(PAGE)
    page = client.get("/guide").text
    assert "<title>Guide – acme/handbook</title>" in page
    assert '<meta name="description" content="Start here. Read the handbook, then run make dev." />' in page
    assert '<meta property="og:title" content="Guide – acme/handbook" />' in page
    assert '<meta property="og:description" content="Start here. Read the handbook, then run make dev." />' in page
    assert f'<link rel="canonical" href="{URL}/guide" />' in page


def test_public_home_page_has_the_site_address_as_canonical(client, configure):
    configure(private=False)
    page = client.get("/").text
    assert "<title>Home – acme/handbook</title>" in page
    assert f'<link rel="canonical" href="{URL}/" />' in page
    assert 'name="description"' not in page


def test_page_text_is_escaped_in_its_tags(client, configure, data_dir):
    configure(private=False)
    (data_dir / "docs" / "guide.md").write_text('# A "quoted" <title>\n\nText with "quotes" & <tags>.')
    page = client.get("/guide").text
    assert "<title>A &quot;quoted&quot; &lt;title&gt; – acme/handbook</title>" in page
    assert 'content="Text with &quot;quotes&quot; &amp; &lt;tags&gt;." />' in page


def test_private_page_shows_nothing_of_the_docs(client, configure):
    configure(private=True)
    page = client.get("/guide").text
    assert "<title>Ohara</title>" in page
    assert "Guide" not in page and "acme" not in page and "og:" not in page


def test_other_paths_keep_the_app_title(client, configure):
    configure(private=False)
    assert "<title>Ohara</title>" in client.get("/-/changes").text
    assert "<title>Ohara</title>" in client.get("/missing").text


def test_public_docs_are_open_to_search_engines(client, configure):
    configure(private=False)
    assert client.get("/robots.txt").text == f"User-agent: *\nDisallow: /api/\n\nSitemap: {URL}/sitemap.xml\n"
    sitemap = client.get("/sitemap.xml")
    assert sitemap.headers["content-type"] == "application/xml"
    assert f"<loc>{URL}/</loc>" in sitemap.text and f"<loc>{URL}/guide</loc>" in sitemap.text


def test_sitemap_leaves_out_ignored_pages(client, configure, data_dir):
    configure(private=False)
    (data_dir / "docs" / ".oharaignore").write_text("guide.md\n")
    assert "guide" not in client.get("/sitemap.xml").text


def test_private_docs_ask_not_to_be_crawled(client, configure):
    configure(private=True)
    assert client.get("/robots.txt").text == "User-agent: *\nDisallow: /\n"
    assert client.get("/sitemap.xml").status_code == 404


def test_instance_not_set_up_asks_not_to_be_crawled(client):
    assert client.get("/robots.txt").text == "User-agent: *\nDisallow: /\n"
    assert client.get("/sitemap.xml").status_code == 404


def test_summary_is_the_first_paragraph_as_plain_text():
    assert docs.summary(PAGE.removeprefix("# Guide")) == "Start here. Read the handbook, then run make dev."
    assert docs.summary("# Title\n\n```bash\nmake dev\n```\n\n- one\n- two\n\n| a | b |\n") == ""
    long = docs.summary("word " * 100)
    assert len(long) <= docs.SUMMARY_LENGTH and long.endswith("word…")
