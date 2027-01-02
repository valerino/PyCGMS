"""Tests for the Connect-by-Address and Save-Current-BBS menu options."""
import json

import pytest

import bbs_terminal
from bbs_terminal import (
    BBSTerminal,
    ConnectAddressDialog,
    SaveCurrentBBSDialog,
    parse_bbs_address,
)


@pytest.fixture
def app(monkeypatch, tmp_path):
    terminal = BBSTerminal()  # needs font BMPs in the repo directory
    monkeypatch.chdir(tmp_path)
    yield terminal
    terminal.destroy()


def test_parse_bbs_address():
    assert parse_bbs_address("example.org") == ("example.org", 23)
    assert parse_bbs_address("  example.org:64128  ") == ("example.org", 64128)
    assert parse_bbs_address("telnet://example.org:64128") == ("example.org", 64128)
    assert parse_bbs_address("http://example.org/") == ("example.org", 23)
    for bad in (
        "",
        ":23",
        "example.org:abc",
        "example.org:0",
        "example.org:70000",
        "bad host:23",
    ):
        with pytest.raises(ValueError):
            parse_bbs_address(bad)


def test_menu_entries(app):
    labels = [
        app.file_menu.entrycget(i, "label")
        for i in range(app.file_menu.index("end") + 1)
        if app.file_menu.type(i) == "command"
    ]
    assert "Connect by Address..." in labels
    assert "Save Current BBS..." in labels


def test_connect_by_address(app, monkeypatch):
    calls = []
    monkeypatch.setattr(app, "connect_bbs", lambda *a, **kw: calls.append((a, kw)))

    def auto_ok(dialog):
        dialog.address_var.set("bbs.example.org:64128")
        dialog.ok()

    monkeypatch.setattr(app, "wait_window", auto_ok)
    app.show_connect_by_address()
    assert calls == [(("bbs.example.org", 64128), {"connection_mode": app.connection_mode})]

    errors = []
    monkeypatch.setattr(bbs_terminal.messagebox, "showerror", lambda *a, **kw: errors.append(a))
    bad = ConnectAddressDialog(app)
    bad.address_var.set("bbs.example.org:99999")
    bad.ok()
    assert bad.result is None and errors
    bad.destroy()


def test_save_current_bbs(app, monkeypatch, tmp_path):
    (tmp_path / "bbs_config.json").write_text(
        json.dumps(
            {
                "keep_me": 42,
                "bbs_list": [{"name": "Existing", "host": "bbs.example.org", "port": 23}],
                "favorites": [],
            }
        )
    )
    app.connected = True
    app.current_bbs_host = "bbs.example.org"
    app.current_bbs_port = 23
    app.current_bbs_username = "user"
    app.current_bbs_password = "pass"
    app.current_bbs_delay = 150
    app.current_bbs_connection_mode = "comport"
    app.current_bbs_emulation = "C64 80col"
    monkeypatch.setattr(bbs_terminal.messagebox, "showinfo", lambda *a, **kw: None)

    def auto_save(dialog):
        dialog.name_var.set("My BBS")
        dialog.in_list_var.set(True)
        dialog.in_fav_var.set(True)
        dialog.ok()

    monkeypatch.setattr(app, "wait_window", auto_save)
    app.show_save_current_bbs()

    saved = json.loads((tmp_path / "bbs_config.json").read_text())
    assert saved["keep_me"] == 42
    assert len(saved["bbs_list"]) == 1
    assert saved["bbs_list"][0]["name"] == "My BBS"
    assert saved["bbs_list"][0]["username"] == "user"
    assert saved["bbs_list"][0]["password"] == "pass"
    assert saved["bbs_list"][0]["send_delay"] == 150
    assert saved["bbs_list"][0]["connection_mode"] == "comport"
    assert saved["bbs_list"][0]["emulation"] == "C64 80col"
    assert saved["favorites"] == [saved["bbs_list"][0]]


def test_save_current_bbs_favorites_only(app, monkeypatch, tmp_path):
    (tmp_path / "bbs_config.json").write_text(json.dumps({"bbs_list": [], "favorites": []}))
    app.connected = True
    app.current_bbs_host = "new.example.org"
    app.current_bbs_port = 6400
    monkeypatch.setattr(bbs_terminal.messagebox, "showinfo", lambda *a, **kw: None)

    def auto_save(dialog):
        dialog.in_list_var.set(False)
        dialog.in_fav_var.set(True)
        dialog.ok()

    monkeypatch.setattr(app, "wait_window", auto_save)
    app.show_save_current_bbs()
    saved = json.loads((tmp_path / "bbs_config.json").read_text())
    assert saved["bbs_list"] == []
    assert saved["favorites"][0]["host"] == "new.example.org"
    assert saved["favorites"][0]["port"] == 6400


def test_connect_bbs_tracks_state_for_saving(app, monkeypatch):
    monkeypatch.setattr(
        bbs_terminal, "BBSConnection", lambda cfg, parser: type(
            "FakeConn", (), {"connect": lambda self: True, "send_raw": lambda self, data: None}
        )()
    )
    app.connect_bbs("direct.example.org", 64128, connection_mode="ip")
    assert app.connected
    assert app.current_bbs_host == "direct.example.org"
    assert app.current_bbs_port == 64128
    assert app.bbs_var.get() == "direct.example.org:64128"
    assert app.current_bbs_connection_mode == "ip"
    assert app.current_bbs_emulation == "C64 40col"


def test_status_bar_shows_bbs_name_and_url(app, monkeypatch):
    monkeypatch.setattr(
        bbs_terminal, "BBSConnection", lambda cfg, parser: type(
            "FakeConn", (), {
                "connect": lambda self: True,
                "send_raw": lambda self, data: None,
                "disconnect": lambda self: None,
            }
        )()
    )
    app.connect_bbs_entry(
        {"name": "RapidFire BBS", "host": "rapidfire.example.org", "port": 64128}
    )
    assert app.bbs_var.get() == "rapidfire.example.org:64128"
    assert "RapidFire BBS" in app.status_var.get()
    assert "rapidfire.example.org" not in app.status_var.get()
    app.update_status_connected()
    assert "RapidFire BBS" in app.status_var.get()
    assert "rapidfire.example.org" not in app.status_var.get()
    app.disconnect()
    assert app.bbs_var.get() == ""


def test_save_current_bbs_requires_connection(app, monkeypatch, tmp_path):
    warns = []
    monkeypatch.setattr(bbs_terminal.messagebox, "showwarning", lambda *a, **kw: warns.append(a))
    app.show_save_current_bbs()
    assert warns
    assert not (tmp_path / "bbs_config.json").exists()


def test_save_dialog_validation(app, monkeypatch):
    errors = []
    monkeypatch.setattr(bbs_terminal.messagebox, "showerror", lambda *a, **kw: errors.append(a))
    dialog = SaveCurrentBBSDialog(app, {"name": "Test", "host": "test.org", "port": 23})
    dialog.name_var.set("   ")
    dialog.ok()
    assert dialog.result is None and errors
    dialog.name_var.set("Test")
    dialog.in_list_var.set(False)
    dialog.in_fav_var.set(False)
    dialog.ok()
    assert dialog.result is None and len(errors) == 2
    dialog.destroy()
