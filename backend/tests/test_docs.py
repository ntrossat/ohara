from ohara import docs
from tests.conftest import tarball


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_title_from_front_matter_then_heading_then_filename(tmp_path):
    write(tmp_path, "a.md", "---\ntitle: From meta\n---\n# Heading\n")
    write(tmp_path, "b.md", "Intro\n\n# From heading\n")
    write(tmp_path, "getting-started.md", "No heading here")
    titles = [n["title"] for n in docs.build_nav(tmp_path)]
    assert titles == ["From heading", "From meta", "Getting started"]


def test_nav_mirrors_folders_and_uses_index_pages(tmp_path):
    write(tmp_path, "README.md", "# Home")
    write(tmp_path, "guidelines/index.md", "# Guidelines")
    write(tmp_path, "guidelines/python.md", "# Python")
    write(tmp_path, "architecture/overview.md", "# Overview")
    write(tmp_path, ".github/template.md", "# Hidden")
    write(tmp_path, "notes.txt", "not markdown")

    nav = docs.build_nav(tmp_path)

    assert nav == [
        {
            "title": "Architecture",
            "path": None,
            "folder": "architecture",
            "children": [{"title": "Overview", "path": "architecture/overview", "children": []}],
        },
        {
            "title": "Guidelines",
            "path": "guidelines",
            "folder": "guidelines",
            "children": [{"title": "Python", "path": "guidelines/python", "children": []}],
        },
    ]


def test_folders_with_only_images_are_hidden(tmp_path):
    write(tmp_path, "guide.md", "# Guide")
    write(tmp_path, "assets/logo.png", "png")
    write(tmp_path, "assets/icons/arrow.svg", "<svg/>")
    assert [n["title"] for n in docs.build_nav(tmp_path)] == ["Guide"]


def test_oharaignore_hides_folders_and_pages_but_keeps_their_files(tmp_path):
    write(tmp_path, ".oharaignore", "# hidden from the menu\nresources/\ndrafts/*.md\nscratch.md\n")
    write(tmp_path, "guide.md", "# Guide")
    write(tmp_path, "resources/README.md", "# Resources")
    write(tmp_path, "resources/video.mp4", "mp4")
    write(tmp_path, "drafts/idea.md", "# Idea")
    write(tmp_path, "team/scratch.md", "# Scratch")
    write(tmp_path, "team/roles.md", "# Roles")

    assert [n["title"] for n in docs.build_nav(tmp_path)] == ["Guide", "Team"]
    assert [path for path, _, _ in docs.pages(tmp_path)] == ["guide", "team/roles"]
    assert docs.resolve_file(tmp_path, "resources/video.mp4")
    assert docs.read_page(tmp_path, "resources")["title"] == "Resources"


def test_pages_are_sorted_by_title(tmp_path):
    write(tmp_path, "a.md", "# Zulu")
    write(tmp_path, "z.md", "# Alpha")
    write(tmp_path, "m/README.md", "# mike")
    assert [n["title"] for n in docs.build_nav(tmp_path)] == ["Alpha", "mike", "Zulu"]


def test_pages_with_an_order_come_first_then_the_rest_by_title(tmp_path):
    write(tmp_path, "a.md", "# Alpha")
    write(tmp_path, "b.md", "---\norder: 2\n---\n# Bravo")
    write(tmp_path, "c/README.md", "---\norder: 1\n---\n# Charlie")
    write(tmp_path, "c/y.md", "# Yankee")
    write(tmp_path, "c/z.md", "---\norder: 1.5\n---\n# Zulu")
    write(tmp_path, "d.md", "---\norder: first\n---\n# Delta")
    nav = docs.build_nav(tmp_path)
    assert [n["title"] for n in nav] == ["Charlie", "Bravo", "Alpha", "Delta"]
    assert [n["title"] for n in nav[0]["children"]] == ["Zulu", "Yankee"]


def test_read_page_strips_front_matter_and_finds_index(tmp_path):
    write(tmp_path, "README.md", "---\nowner: ada\n---\n# Home\nWelcome")
    write(tmp_path, "guides/index.md", "# Guides")
    assert docs.read_page(tmp_path, "") == {
        "title": "Home", "file": "README.md", "markdown": "# Home\nWelcome", "meta": {"owner": "ada"}
    }
    assert docs.read_page(tmp_path, "guides")["file"] == "guides/index.md"
    assert docs.read_page(tmp_path, "missing") is None


def test_paths_cannot_escape_docs_dir(tmp_path):
    root = tmp_path / "docs"
    write(root, "page.md", "# Page")
    write(tmp_path, "secret.md", "# Secret")
    assert docs.read_page(root, "../secret") is None
    assert docs.resolve_file(root, "../secret.md") is None
    assert docs.resolve_file(root, "page.md") == (root / "page.md").resolve()


def test_bad_front_matter_is_treated_as_text(tmp_path):
    write(tmp_path, "a.md", "---\n: [unclosed\n---\n# Title")
    assert docs.read_page(tmp_path, "a")["title"] == "Title"


def test_extract_strips_prefix_and_replaces_previous_snapshot(tmp_path):
    root = tmp_path / "docs"
    write(root, "old.md", "# Old")
    docs.extract(tarball({"README.md": "# Home", "a/b.md": "# B"}), root)
    assert (root / "README.md").read_text() == "# Home"
    assert (root / "a/b.md").read_text() == "# B"
    assert not (root / "old.md").exists()


def test_extract_skips_links_and_escaping_paths(tmp_path):
    root = tmp_path / "docs"
    docs.extract(tarball({"ok.md": "# Ok", "../../evil.md": "x"}, links=[("link.md", "/etc/passwd")]), root)
    assert (root / "ok.md").exists()
    assert not (root / "link.md").exists()
    assert not (tmp_path / "evil.md").exists()


def test_readers_search_the_text_as_they_type(client, configure, data_dir):
    configure(private=False)
    (data_dir / "docs" / "billing.md").write_text("# Billing\n\nWe retry failed charges once.")
    docs.index(data_dir / "docs")
    assert client.get("/api/search", params={"q": "retry charges"}).json() == [
        {"path": "billing", "title": "Billing", "snippet": "We retry failed charges once."}
    ]
    assert [found["path"] for found in client.get("/api/search", params={"q": "failed char"}).json()] == ["billing"]
    assert client.get("/api/search", params={"q": "refund"}).json() == []
    assert client.get("/api/search").json() == []


def test_private_search_requires_sign_in(client, configure):
    configure(private=True)
    assert client.get("/api/search", params={"q": "guide"}).status_code == 401


def test_a_swap_interrupted_before_cleanup_leaves_nothing_in_the_menu(tmp_path, monkeypatch):
    write(tmp_path, "api/guide.md", "# Old")
    write(tmp_path, ".api.new/guide.md", "# New")
    monkeypatch.setattr(docs.shutil, "rmtree", lambda *args, **kwargs: None)  # the old folder is never removed
    docs.swap(tmp_path / ".api.new", tmp_path / "api")
    assert [node["title"] for node in docs.build_nav(tmp_path)] == ["Api"]
    assert [page for page, _, _ in docs.pages(tmp_path)] == ["api/guide"]
