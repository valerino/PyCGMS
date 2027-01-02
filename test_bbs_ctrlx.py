"""Ctrl-X (0x18) must reach the BBS both as a terminal key and as transfer abort."""
from types import SimpleNamespace

import pytest

import bbs_terminal
from bbs_terminal import BBSTerminal, TransferProgressDialog


class FakeConn:
    def __init__(self):
        self.sent = []

    def send_key(self, byte_val):
        self.sent.append(bytes([byte_val]))
        return True

    def send_raw(self, data):
        self.sent.append(bytes(data))
        return True


class FakeTransfer:
    def __init__(self, conn=None):
        self.conn = conn
        self.cancelled = False
        self.sent = []

    def send_raw(self, data):
        self.sent.append(bytes(data))
        return self.conn.send_raw(data) if self.conn else True

    def cancel(self):
        self.cancelled = True


@pytest.fixture
def app(monkeypatch, tmp_path):
    terminal = BBSTerminal()
    monkeypatch.chdir(tmp_path)
    yield terminal
    terminal.destroy()


def test_ctrlx_terminal_key_sends_0x18(app):
    conn = FakeConn()
    app.connected = True
    app.bbs_connection = conn
    event = SimpleNamespace(keysym="x", char="\x18", state=0x4)
    app.on_key_press(event)
    assert conn.sent == [b"\x18"]


def test_ctrlx_forwards_0x18_during_non_punter_transfer(app):
    conn = FakeConn()
    app.bbs_connection = conn
    app.transfer_active = True
    ft = FakeTransfer(conn)
    dlg = TransferProgressDialog(
        app, "ZModem Download", is_upload=False, is_punter=False,
        bbs_connection=conn,
    )
    dlg.file_transfer = ft
    app.active_progress = dlg
    dlg.update()

    # Focus a child widget to prove the dialog catches Ctrl-X regardless of focus.
    def buttons(widget):
        found = []
        for child in widget.winfo_children():
            if child.winfo_class() in ("TButton", "Button"):
                found.append(child)
            found.extend(buttons(child))
        return found

    buttons(dlg)[-1].focus_force()
    dlg.update()
    buttons(dlg)[-1].event_generate("<KeyPress>", keysym="x", state=4)
    dlg.update()

    assert ft.cancelled
    assert ft.sent == [b"\x18"]
    assert conn.sent == [b"\x18"]  # no duplicate fallback byte


def test_abort_fallback_sends_single_0x18(app):
    conn = FakeConn()
    app.bbs_connection = conn
    ft = FakeTransfer(conn)
    app.active_transfer = ft
    app.active_progress = None
    app._abort_active_transfer()
    assert ft.cancelled
    assert ft.sent == [b"\x18"]
    assert conn.sent == [b"\x18"]
