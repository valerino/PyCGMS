"""Tests for the BBS list download sources and selection dialog."""
import json
from types import SimpleNamespace

import pytest

import bbs_terminal
from bbs_terminal import (
    BBSEditDialog,
    BBSDialDialog,
    BBSTerminal,
    BBS_LIST_SOURCES,
    DownloadBBSDialog,
    parse_commodorebbs_com,
    parse_commodoregames_net,
    strip_bbs_protocol,
)

PINGER_URL = "https://www.commodoregames.net/c64-bbs-pinger/index.php"
CBBS_URL = "https://commodorebbs.com/api/bbs"

PINGER_HTML = """
<tr>
  <td>Online Board</td>
  <td><code class="text-muted">online.example.org</code></td>
  <td>6400</td>
  <td><span class="badge bg-success">online</span></td>
</tr>
<tr>
  <td>Offline Board</td>
  <td><code class="text-muted">offline.example.org</code></td>
  <td>6400</td>
  <td><span class="badge bg-danger">offline</span></td>
</tr>
<tr>
  <td>No Code</td>
  <td>n/a</td>
  <td>23</td>
  <td><span class="badge bg-success">online</span></td>
</tr>
"""

CBBS_JSON = json.dumps(
    [
        {
            "name": " Online Board",
            "address": "online.example.org",
            "port": 6400,
            "online": True,
        },
        {
            "name": "New Board",
            "address": "new.example.org",
            "port": 23,
            "online": True,
        },
        {
            "name": "Offline Board",
            "address": "offline.example.org",
            "port": 23,
            "online": False,
        },
        {"name": "Dial-up", "address": "Dial up", "port": 0, "online": True},
        {"name": "Bad Address", "address": "None", "port": 6400, "online": True},
        {"name": "Two Hosts", "address": "a.org or b.org", "port": 6400, "online": True},
        {"name": "No Port", "address": "noport.example.org", "port": 0, "online": True},
    ]
)


class FakeResponse:
    def __init__(self, page):
        self.page = page

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def read(self):
        return self.page.encode("utf-8")


@pytest.fixture
def app(monkeypatch, tmp_path):
    terminal = BBSTerminal()  # needs font BMPs in the repo directory
    monkeypatch.chdir(tmp_path)
    dialog = BBSDialDialog(terminal)
    yield dialog
    dialog.destroy()
    terminal.destroy()


def test_parse_commodoregames_net():
    assert parse_commodoregames_net(PINGER_HTML) == [
        {"name": "Online Board", "host": "online.example.org", "port": 6400}
    ]


def test_parse_commodorebbs_com():
    assert parse_commodorebbs_com(CBBS_JSON) == [
        {"name": "Online Board", "host": "online.example.org", "port": 6400},
        {"name": "New Board", "host": "new.example.org", "port": 23},
    ]


def test_sources_configured():
    assert set(BBS_LIST_SOURCES) == {"commodoregames.net", "commodorebbs.com"}
    assert BBS_LIST_SOURCES["commodorebbs.com"] == (CBBS_URL, parse_commodorebbs_com)


def test_download_dialog_selection(app, monkeypatch):
    errors = []
    monkeypatch.setattr(bbs_terminal.messagebox, "showerror", lambda *a, **kw: errors.append(a))
    dialog = DownloadBBSDialog(app)
    for var in dialog.vars.values():
        var.set(False)
    dialog.ok()
    assert errors
    dialog.destroy()

    pages = {PINGER_URL: PINGER_HTML, CBBS_URL: CBBS_JSON}
    called = []
    monkeypatch.setattr(
        bbs_terminal.urllib.request,
        "urlopen",
        lambda url, timeout=20: (called.append(url), FakeResponse(pages[url]))[1],
    )
    monkeypatch.setattr(
        app,
        "wait_window",
        lambda d: (d.vars["commodorebbs.com"].set(False), d.ok()),
    )
    monkeypatch.setattr(bbs_terminal.messagebox, "showinfo", lambda *a, **kw: None)
    app.download_c64_list()
    assert called == [PINGER_URL]


def test_download_both_sources(app, monkeypatch, tmp_path):
    pages = {PINGER_URL: PINGER_HTML, CBBS_URL: CBBS_JSON}
    called = []
    monkeypatch.setattr(
        bbs_terminal.urllib.request,
        "urlopen",
        lambda url, timeout=20: (called.append(url), FakeResponse(pages[url]))[1],
    )
    monkeypatch.setattr(app, "wait_window", lambda dialog: dialog.ok())
    monkeypatch.setattr(bbs_terminal.messagebox, "showinfo", lambda *a, **kw: None)
    app.bbs_list = []
    app.download_c64_list()

    assert set(called) == set(pages)
    assert [(b["name"], b["host"], b["port"]) for b in app.bbs_list] == [
        ("Online Board", "online.example.org", 6400),
        ("New Board", "new.example.org", 23),
    ]
    saved = json.loads((tmp_path / "bbs_config.json").read_text())
    assert len(saved["bbs_list"]) == 2


def test_strip_bbs_protocol():
    assert strip_bbs_protocol("telnet://bbs.example.org") == "bbs.example.org"
    assert strip_bbs_protocol("http://online-bbs.selfhost.bz/") == "online-bbs.selfhost.bz"
    assert strip_bbs_protocol("https://bbs.example.org:6400/") == "bbs.example.org:6400"
    assert strip_bbs_protocol(" bbs.example.org ") == "bbs.example.org"


def test_parsers_strip_protocol():
    html_page = """
    <tr>
      <td>Proto Board</td>
      <td><code class="text-muted">telnet://bbs.example.org</code></td>
      <td>6400</td>
      <td><span class="badge bg-success">online</span></td>
    </tr>
    """
    assert parse_commodoregames_net(html_page) == [
        {"name": "Proto Board", "host": "bbs.example.org", "port": 6400}
    ]
    page = json.dumps(
        [
            {
                "name": "Telnet Board",
                "address": "telnet://bbs.retrohack.se",
                "port": 23,
                "online": True,
            },
            {
                "name": "Web Board",
                "address": "http://online-bbs.selfhost.bz/",
                "port": 23,
                "online": True,
            },
        ]
    )
    assert parse_commodorebbs_com(page) == [
        {"name": "Telnet Board", "host": "bbs.retrohack.se", "port": 23},
        {"name": "Web Board", "host": "online-bbs.selfhost.bz", "port": 23},
    ]


def test_load_existing_list_strips_protocol(app, monkeypatch, tmp_path):
    (tmp_path / "bbs_config.json").write_text(
        json.dumps(
            {
                "bbs_list": [
                    {
                        "name": "Online BBS",
                        "host": "http://online-bbs.selfhost.bz/",
                        "port": 23,
                    }
                ],
                "favorites": [
                    {
                        "name": "Telnet BBS",
                        "host": "telnet://bbs.retrohack.se",
                        "port": 6400,
                    }
                ],
            }
        )
    )
    monkeypatch.chdir(tmp_path)
    app.load_bbs_list()
    app.refresh_listbox()
    assert app.bbs_list[0]["host"] == "online-bbs.selfhost.bz"
    assert app.favorites[0]["host"] == "bbs.retrohack.se"
    assert "online-bbs.selfhost.bz:23" in app.listbox.get(0)


def test_edit_and_import_strip_protocol(app, monkeypatch):
    dialog = BBSEditDialog(app, None)
    dialog.name_var.set("New Board")
    dialog.host_var.set("telnet://new.example.org/")
    dialog.save()
    assert dialog.result["host"] == "new.example.org"
    dialog.destroy()

    existing = [{"name": "New Board", "host": "new.example.org", "port": 23}]
    added, skipped = app._merge_entries(
        existing,
        [
            {"name": "New Board", "host": "telnet://new.example.org", "port": 23},
            {"name": "Other Board", "host": "http://other.example.org/", "port": 6400},
        ],
    )
    assert (added, skipped) == (1, 1)
    assert existing[1]["host"] == "other.example.org"


def test_letter_key_scrolls_to_entry(app):
    app.bbs_list = [
        {"name": name, "host": f"{name.lower()}.example.org", "port": 23}
        for name in ("Alpha", "Beta", "Fire", "Fox")
        + tuple(f"M{i:02d}" for i in range(50))
        + ("Zebra",)
    ]
    app.refresh_listbox()
    assert app.on_letter_key(SimpleNamespace(keysym="f", state=0)) == "break"
    assert app.listbox.curselection() == (2,)
    assert app.on_letter_key(SimpleNamespace(keysym="Z", state=0)) == "break"
    assert app.listbox.curselection() == (len(app.bbs_list) - 1,)
    assert app.listbox.yview()[0] > 0
    assert app.on_letter_key(SimpleNamespace(keysym="f", state=0x04)) is None

    app.notebook.select(1)
    app.favorites = [{"name": "Zebra", "host": "zebra.example.org", "port": 23}]
    app.refresh_favorites_listbox()
    assert app.on_letter_key(SimpleNamespace(keysym="Z", state=0)) == "break"
    assert app.fav_listbox.curselection() == (0,)
