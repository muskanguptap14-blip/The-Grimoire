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


def test_new_import_rewrites_parse_and_are_idempotent():
    src = "import tkMessageBox, tkFileDialog, UserDict, SimpleXMLRPCServer\n"
    out = rewrite(src)
    ast.parse(out)
    assert rewrite(out) == out
    for old in ("tkMessageBox", "tkFileDialog", "UserDict", "SimpleXMLRPCServer"):
        assert old not in out


def test_phantomjs_is_renamed_in_manifests():
    entry = nodejs.load_node_map()["renames"]["phantomjs"]
    assert entry == {"new": "phantomjs-prebuilt", "range": "^2.1.16"}
    text = '{\n  "dependencies": {\n    "phantomjs": "^2.1.7"\n  }\n}\n'
    fixed, findings = nodejs.fix_manifest(text, "package.json")
    assert json.loads(fixed)["dependencies"] == {"phantomjs": "npm:phantomjs-prebuilt@^2.1.16"}
    assert [f.rule_id for f in findings] == ["NODE_RENAMED_PACKAGE"]
    assert nodejs.fix_manifest(fixed, "package.json")[0] == fixed
