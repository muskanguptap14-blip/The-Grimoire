import random

import pytest

from grimoire import autopsy, scan
from grimoire.models import Finding


def make_repo(root, files):
    for rel, content in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(content if isinstance(content, bytes) else content.encode())
    return root


def rules(report):
    return sorted((f.file, f.line, f.rule_id) for f in report.findings)


def test_syntax_errors_py2_and_unparseable(tmp_path):
    make_repo(tmp_path, {
        "old.py": 'print "x"\ntry:\n    pass\nexcept ValueError, e:\n    pass\n',
        "broken.py": "def f(:\n    pass\n",
        "fine.py": "x = 1\n",
    })
    report = autopsy.autopsy(tmp_path)
    got = rules(report)
    assert ("old.py", 1, "PRINT_STMT") in got
    assert ("old.py", 4, "EXCEPT_AS") in got
    assert ("broken.py", 1, "UNPARSEABLE") in got
    assert not [f for f in report.findings if f.file == "fine.py"]
    by_rule = {f.rule_id: f for f in report.findings}
    assert by_rule["PRINT_STMT"].repair_class == "AUTOMATIC" and by_rule["PRINT_STMT"].severity == "ERROR"
    assert by_rule["UNPARSEABLE"].repair_class == "MANUAL" and by_rule["UNPARSEABLE"].severity == "CRITICAL"


def test_import_analysis(tmp_path):
    make_repo(tmp_path, {
        "app.py": ("import os\nimport json\nimport urllib2\nimport local\nimport pkg.gone\nimport mystery\n"
                   "import yaml\nimport requests\nfrom . import sibling\nfrom .nothere import z\n"
                   "try:\n    import optional_thing\nexcept ImportError:\n    optional_thing = None\n"),
        "local.py": "x = 1\n",
        "sibling.py": "y = 1\n",
        "pkg/__init__.py": "",
        "requirements.txt": "PyYAML\n",
    })
    report = autopsy.autopsy(tmp_path)
    got = {(f.rule_id, f.line) for f in report.findings if f.file == "app.py"}
    assert ("OUTDATED_IMPORT", 3) in got
    assert ("BROKEN_IMPORT", 5) in got
    assert ("UNKNOWN_IMPORT", 6) in got
    assert ("MISSING_DEPENDENCY", 8) in got
    assert ("BROKEN_IMPORT", 10) in got
    assert not {l for r, l in got if l in (1, 2, 4, 7, 9, 12)}
    missing = [f for f in report.findings if f.rule_id == "MISSING_DEPENDENCY"][0]
    assert missing.repair_class == "AUTOMATIC"


def test_missing_dependency_is_manual_without_requirements_txt(tmp_path):
    make_repo(tmp_path, {"a.py": "import requests\n"})
    f = [x for x in autopsy.autopsy(tmp_path).findings if x.rule_id == "MISSING_DEPENDENCY"]
    assert len(f) == 1 and f[0].repair_class == "MANUAL"


def test_declared_via_pyproject_setup_cfg_setup_py(tmp_path):
    make_repo(tmp_path, {
        "a.py": "import requests\nimport yaml\nimport numpy\nimport six\n",
        "pyproject.toml": '[project]\nname = "x"\ndependencies = ["requests>=2"]\n',
        "setup.cfg": "[options]\ninstall_requires =\n    PyYAML\n",
        "setup.py": "from setuptools import setup\nsetup(name='x', install_requires=['numpy'])\n",
    })
    report = autopsy.autopsy(tmp_path)
    got = [(f.rule_id, f.line) for f in report.findings if f.file == "a.py"]
    assert got == [("MISSING_DEPENDENCY", 4)]


def test_invalid_manifests_reported(tmp_path):
    make_repo(tmp_path, {"pyproject.toml": "[project\n", "setup.cfg": "no header\n"})
    report = autopsy.autopsy(tmp_path)
    assert sorted(f.file for f in report.findings if f.rule_id == "INVALID_MANIFEST") == ["pyproject.toml", "setup.cfg"]


def test_dependency_findings_from_requirements(tmp_path):
    make_repo(tmp_path, {"requirements.txt": "PIL==1.1.7\ndistribute\n!!x\nnumpy\nnumpy\n"})
    report = autopsy.autopsy(tmp_path)
    ids = sorted(f.rule_id for f in report.findings)
    assert ids == ["BAD_PIN", "DUPLICATE_REQUIREMENT", "MALFORMED_REQUIREMENT", "REMOVED_PACKAGE", "RENAMED_PACKAGE"]
    assert all(f.repair_class == "AUTOMATIC" for f in report.findings)


def test_unsupported_is_never_a_pass(tmp_path):
    make_repo(tmp_path, {"index.js": "var a;", "app.go": "package main", "package.json": "{}"})
    report = autopsy.autopsy(tmp_path)
    assert {f.rule_id for f in report.findings} == {"UNSUPPORTED_LANGUAGE", "UNSUPPORTED_MANIFEST"}
    assert report.cause_of_death == ()
    assert ("javascript", "UNSUPPORTED", 1) in report.coverage
    assert ("package.json", "UNSUPPORTED", 1) in report.coverage
    assert not any(status == "ANALYZED" for _, status, _ in report.coverage)
    assert "no failures detected by supported analyzers" in autopsy.format_report(report)


def test_error_handling_for_bad_files(tmp_path):
    make_repo(tmp_path, {"bin.py": b"\x00\x01\x02", "latin.py": b"s = '\xe9'\n", "ok.py": "x = 1\n"})
    report = autopsy.autopsy(tmp_path)
    assert sorted((f.file, f.rule_id) for f in report.findings) == [("bin.py", "BAD_ENCODING"), ("latin.py", "BAD_ENCODING")]


def test_invalid_repo_path(tmp_path):
    report = autopsy.autopsy(tmp_path / "nope")
    assert [f.rule_id for f in report.findings] == ["INVALID_REPO"]


def test_cause_of_death_ranking_ties_alphabetical():
    def f(cat):
        return Finding("R", cat, "a", 1, "r", "ERROR", "MANUAL")

    ranked = autopsy.cause_of_death([f("SYNTAX"), f("IMPORT"), f("DEPENDENCY"), f("DEPENDENCY"), f("SYNTAX"), f("MANIFEST")])
    assert ranked == (("DEPENDENCY", 2), ("SYNTAX", 2), ("IMPORT", 1), ("MANIFEST", 1))
    info = Finding("R", "SYNTAX", "a", 1, "r", "INFO", "MANUAL")
    assert autopsy.cause_of_death([info]) == ()


def test_report_deterministic_and_independent_of_scan_order(tmp_path, monkeypatch):
    make_repo(tmp_path, {
        "a.py": 'print "a"\nimport urllib2\n', "b.py": "import zzz\n", "c/d.py": "def f(:\n",
        "requirements.txt": "PIL\n",
    })
    base = autopsy.autopsy(tmp_path)
    assert autopsy.autopsy(tmp_path) == base
    real = scan.scan_repo

    def shuffled(root):
        result = real(root)
        files = list(result.files)
        random.Random(7).shuffle(files)
        return type(result)(tuple(files), result.languages, result.project_types, result.findings)

    monkeypatch.setattr(scan, "scan_repo", shuffled)
    assert autopsy.autopsy(tmp_path) == base


def test_source_is_not_modified(tmp_path):
    make_repo(tmp_path, {"a.py": 'print "a"\n', "requirements.txt": "PIL\n"})
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    autopsy.autopsy(tmp_path)
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == before


def test_json_output_has_no_absolute_paths(tmp_path):
    make_repo(tmp_path, {"a.py": 'print "a"\n'})
    assert str(tmp_path) not in autopsy.report_json(autopsy.autopsy(tmp_path))


def _import_rules(report, path="app.py"):
    return {(f.rule_id, f.line) for f in report.findings if f.file == path and f.rule_id.endswith("_IMPORT")}


def test_local_package_under_lib_is_not_unknown(tmp_path):
    make_repo(tmp_path, {
        "tool/app.py": "import Crypto.Cipher\nfrom Crypto.Hash import MD5\nimport Crypto\n",
        "lib/Crypto/__init__.py": "",
        "lib/Crypto/Cipher/__init__.py": "",
        "lib/Crypto/Hash/MD5.py": "x = 1\n",
    })
    assert _import_rules(autopsy.autopsy(tmp_path), "tool/app.py") == set()


def test_genuinely_missing_import_is_still_unknown(tmp_path):
    make_repo(tmp_path, {
        "app.py": "import Crypto\nimport Crypto.Nope\n",
        "lib/Other/__init__.py": "",
    })
    assert _import_rules(autopsy.autopsy(tmp_path)) == {("UNKNOWN_IMPORT", 1), ("UNKNOWN_IMPORT", 2)}


def test_local_dir_without_init_and_nested_module(tmp_path):
    make_repo(tmp_path, {
        "app.py": "import nspkg\nimport helper\n",
        "a/nspkg/mod.py": "x = 1\n",
        "a/b/helper.py": "x = 1\n",
    })
    assert _import_rules(autopsy.autopsy(tmp_path)) == set()


def test_directory_without_python_does_not_hide_missing_dependency(tmp_path):
    make_repo(tmp_path, {
        "app.py": "import numpy\nimport yaml\nimport emptydir\n",
        "docs/numpy/a.txt": "x",
        "x/yaml/.keep": "",
        "c/emptydir/.keep": "",
    })
    found = {(f.rule_id, f.line) for f in autopsy.autopsy(tmp_path).findings if f.file == "app.py"}
    assert found == {("MISSING_DEPENDENCY", 1), ("MISSING_DEPENDENCY", 2), ("UNKNOWN_IMPORT", 3)}


def test_compiled_extension_submodule_is_not_broken(tmp_path):
    make_repo(tmp_path, {
        "app.py": "import Crypto.Util.strxor\nimport Crypto.Util.nope\n",
        "lib/Crypto/__init__.py": "",
        "lib/Crypto/Util/__init__.py": "",
        "lib/Crypto/Util/strxor.c": "int x;\n",
    })
    assert _import_rules(autopsy.autopsy(tmp_path)) == {("BROKEN_IMPORT", 2)}


@pytest.mark.parametrize("ignored", [".git", "node_modules", "venv", ".venv", "__pycache__", ".grimoire-backup"])
def test_names_only_in_ignored_dirs_are_not_local(tmp_path, ignored):
    make_repo(tmp_path, {
        "app.py": "import ghostpkg\nimport ghostmod\n",
        f"{ignored}/ghostpkg/__init__.py": "",
        f"{ignored}/ghostmod.py": "x = 1\n",
    })
    assert _import_rules(autopsy.autopsy(tmp_path)) == {("UNKNOWN_IMPORT", 1), ("UNKNOWN_IMPORT", 2)}


def test_local_resolution_is_deterministic(tmp_path):
    make_repo(tmp_path, {"app.py": "import Crypto.Cipher\nimport gone\n", "lib/Crypto/Cipher/x.py": ""})
    assert autopsy.autopsy(tmp_path) == autopsy.autopsy(tmp_path)


def test_md5_and_sha_are_manual_with_hashlib_reason_and_untouched(tmp_path):
    src_md5 = "import urllib,md5,time\nh = md5.new('x')\n"
    src_sha = "from sha import new as _hash_new\n"
    make_repo(tmp_path, {"a.py": src_md5, "b.py": src_sha, "c.py": "import pysqlite2\n"})
    report = autopsy.autopsy(tmp_path)
    by_file = {f.file: f for f in report.findings if f.rule_id == "UNKNOWN_IMPORT" and f.file in ("a.py", "b.py")}
    assert set(by_file) == {"a.py", "b.py"}
    assert all(f.repair_class == "MANUAL" and "hashlib" in f.reason for f in by_file.values())
    assert "hashlib.sha1" in by_file["b.py"].reason
    assert (tmp_path / "a.py").read_text() == src_md5 and (tmp_path / "b.py").read_text() == src_sha


def test_md5_in_except_fallback_is_reported(tmp_path):
    make_repo(tmp_path, {"a.py": "try:\n    from hashlib import md5 as h\nexcept ImportError:\n    from md5 import new as h\n"})
    assert _import_rules(autopsy.autopsy(tmp_path), "a.py") == {("UNKNOWN_IMPORT", 4)}


# --------------------------------------------------------------------------- BROKEN_IMPORT C-extension wording

_PLAIN = "module 'pkg.gone' not found in local package 'pkg'"
_SETUP_EXT = "from setuptools import setup, Extension\nsetup(name='x', ext_modules=[Extension('pkg.fast', ['fast.c'])])\n"


def _broken(tmp_path, extra):
    files = {"app.py": "import pkg.gone\n", "pkg/__init__.py": ""}
    files.update(extra)
    make_repo(tmp_path, files)
    return [f for f in autopsy.autopsy(tmp_path).findings if f.rule_id == "BROKEN_IMPORT"]


def _assert_note(found):
    from grimoire.dashboard import results
    from grimoire.models import C_EXTENSION_NOTE

    assert [f.reason for f in found] == [f"{_PLAIN}; {C_EXTENSION_NOTE}"]
    assert "compiled C extension built by setup.py" in found[0].reason
    plan = results.build_plan(found)
    assert "compiled C extension built by setup.py" in plan[0]["action"]
    assert found[0].severity == "ERROR" and found[0].repair_class == "MANUAL" and found[0].line == 1


def test_broken_import_notes_setup_py_extension(tmp_path):
    _assert_note(_broken(tmp_path, {"setup.py": _SETUP_EXT}))


def test_broken_import_notes_nested_setup_py_extension(tmp_path):
    _assert_note(_broken(tmp_path, {"sub/setup.py": _SETUP_EXT}))


def test_broken_import_notes_c_file_without_setup_py(tmp_path):
    _assert_note(_broken(tmp_path, {"src_c/mod.c": "int x;\n"}))


def test_broken_import_notes_python2_setup_py_by_text_fallback(tmp_path):
    py2 = "from distutils.core import setup, Extension\nprint 'x'\nsetup(ext_modules=[Extension('a', ['a.c'])])\n"
    _assert_note(_broken(tmp_path, {"setup.py": py2}))


def test_broken_import_plain_without_c_signals(tmp_path):
    from grimoire.dashboard import results

    found = _broken(tmp_path, {"setup.py": "from setuptools import setup\nsetup(name='x')\n", "README.c.txt": "x"})
    assert [f.reason for f in found] == [_PLAIN]
    assert results.build_plan(found)[0]["action"] == results.RULE_ACTIONS["BROKEN_IMPORT"]


def test_broken_import_ignores_c_files_in_ignored_dirs(tmp_path):
    found = _broken(tmp_path, {"node_modules/x/a.c": "int x;\n", ".git/b.c": ""})
    assert [f.reason for f in found] == [_PLAIN]


def test_broken_import_rule_meta_unchanged():
    from grimoire.models import RULE_META

    assert RULE_META["BROKEN_IMPORT"] == ("IMPORT", "ERROR", "MANUAL")
