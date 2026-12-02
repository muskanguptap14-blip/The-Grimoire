"""Each table entry added after the Stage 6 coverage benchmark has its own test."""

import ast
import json

import pytest

from grimoire import nodejs
from grimoire.codemods import apply_all


def rewrite(src):
    result = apply_all(src, "a.py")
    return src if result.patch is None else result.patch.after


@pytest.mark.parametrize(
    "src,expected",
    [
        ("import tkMessageBox\ntkMessageBox.showinfo('a', 'b')\n",
         "import tkinter.messagebox\ntkinter.messagebox.showinfo('a', 'b')\n"),
        ("from tkMessageBox import showinfo\n", "from tkinter.messagebox import showinfo\n"),
    ],
)
def test_tkmessagebox_entry(src, expected):
    assert rewrite(src) == expected


@pytest.mark.parametrize(
    "src,expected",
    [
        ("import tkFileDialog\nname = tkFileDialog.askopenfilename()\n",
         "import tkinter.filedialog\nname = tkinter.filedialog.askopenfilename()\n"),
        ("from tkFileDialog import askopenfilename\n", "from tkinter.filedialog import askopenfilename\n"),
    ],
)
def test_tkfiledialog_entry(src, expected):
    assert rewrite(src) == expected


@pytest.mark.parametrize(
    "src,expected",
    [
        ("import UserDict\nclass S(UserDict.UserDict):\n    pass\n",
         "import collections\nclass S(collections.UserDict):\n    pass\n"),
        ("from UserDict import UserDict\n", "from collections import UserDict\n"),
    ],
)
def test_userdict_entry(src, expected):
    assert rewrite(src) == expected


@pytest.mark.parametrize(
    "src,expected",
    [
        ("import SimpleXMLRPCServer\ns = SimpleXMLRPCServer.SimpleXMLRPCServer(('', 1))\n",
         "import xmlrpc.server\ns = xmlrpc.server.SimpleXMLRPCServer(('', 1))\n"),
        ("from SimpleXMLRPCServer import SimpleXMLRPCServer\n", "from xmlrpc.server import SimpleXMLRPCServer\n"),
    ],
)
def test_simplexmlrpcserver_entry(src, expected):
    assert rewrite(src) == expected


def test_userdict_only_rewrites_names_that_exist_in_collections():
    # DictMixin and IterableUserDict do not exist in collections: leave them alone.
    for src in (
        "from UserDict import DictMixin\n",
        "from UserDict import UserDict, DictMixin\n",
        "import UserDict\nclass S(UserDict.DictMixin):\n    pass\n",
        "import UserDict\nx = UserDict.IterableUserDict()\n",
        "import UserDict\nclass S(UserDict.UserDict, UserDict.DictMixin):\n    pass\n",
        "import UserDict\nprint(UserDict)\n",
    ):
        assert rewrite(src) == src


def test_userdict_unsupported_use_is_reported_manual(tmp_path):
    from grimoire.autopsy import autopsy

    (tmp_path / "a.py").write_text("from UserDict import DictMixin\n")
    (tmp_path / "c.py").write_text("import UserDict\nx = UserDict.DictMixin\n")
    (tmp_path / "b.py").write_text("import UserDict\nclass S(UserDict.UserDict):\n    pass\n")
    found = {(f.file, f.rule_id, f.repair_class) for f in autopsy(tmp_path).findings}
    assert ("a.py", "UNKNOWN_IMPORT", "MANUAL") in found
    assert not any(p == "a.py" and r == "OUTDATED_IMPORT" for p, r, _ in found)
    assert ("c.py", "UNKNOWN_IMPORT", "MANUAL") in found
    assert not any(p == "c.py" and r == "OUTDATED_IMPORT" for p, r, _ in found)
    assert ("b.py", "OUTDATED_IMPORT", "AUTOMATIC") in found


def test_new_import_rewrites_parse_and_are_idempotent():
    src = "import tkMessageBox, tkFileDialog, UserDict, SimpleXMLRPCServer\n"
    out = rewrite(src)
    ast.parse(out)
    assert rewrite(out) == out
    for old in ("tkMessageBox", "tkFileDialog", "UserDict", "SimpleXMLRPCServer"):
        assert old not in out
