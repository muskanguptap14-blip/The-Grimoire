"""Autopsy: scan a repository and build the structured diagnostic Report (no patching)."""

from __future__ import annotations

import ast
import configparser
import difflib
import json
import os
import re
import sys
import tomllib
from pathlib import PurePosixPath

from . import codemods, imports, nodejs, py2parse, requirements, scan
from .models import (
    C_EXTENSION_NOTE,
    DEATH_CATEGORIES,
    Finding,
    Report,
    make_finding,
    sorted_findings,
)

STDLIB = sys.stdlib_module_names


# --------------------------------------------------------------------------- helpers


def cause_of_death(findings: tuple[Finding, ...] | list[Finding]) -> tuple[tuple[str, int], ...]:
    """Categories ranked by finding count, ties broken alphabetically. INFO findings are excluded."""
    counts: dict[str, int] = {}
    for f in findings:
        if f.category in DEATH_CATEGORIES and f.severity != "INFO":
            counts[f.category] = counts.get(f.category, 0) + 1
    return tuple(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def _changed_lines(before: str, after: str) -> list[int]:
    a, b = before.splitlines(), after.splitlines()
    matcher = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return [i1 + 1 for tag, i1, _i2, _j1, _j2 in matcher.get_opcodes() if tag != "equal"]


def _python2_findings(source: str, path: str) -> list[Finding]:
    """One finding per changed hunk per codemod rule (each rule run alone on the original)."""
    findings: list[Finding] = []
    for rule in codemods.RULES:
        try:
            after, applied = codemods.apply_syntax_rules(source, (rule,))
        except py2parse.Py2ParseError:
            continue
        if not applied:
            continue
        for line in _changed_lines(source, after):
            findings.append(
                make_finding(rule.RULE_ID, path, line, f"Python 2 construct handled by rule {rule.RULE_ID}")
            )
    return findings


# --------------------------------------------------------------------------- declared deps


def _setup_py_requires(source: str) -> set[str]:
    names: set[str] = set()
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return names
    for node in ast.walk(tree):
        if isinstance(node, ast.keyword) and node.arg in ("install_requires", "setup_requires", "tests_require"):
            if isinstance(node.value, (ast.List, ast.Tuple)):
                for elt in node.value.elts:
                    if isinstance(elt, ast.Constant) and isinstance(elt.value, str):
                        name = requirements.requirement_name(elt.value)
                        if name:
                            names.add(requirements.normalize(name))
    return names


def _manifest_deps(path: str, text: str) -> tuple[set[str], list[Finding]]:
    """Declared dependency names and findings for pyproject.toml / setup.cfg."""
    names: set[str] = set()
    findings: list[Finding] = []
    if path.endswith("pyproject.toml"):
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            return names, [make_finding("INVALID_MANIFEST", path, 0, f"invalid TOML: {exc}")]
        for spec in data.get("project", {}).get("dependencies", []) or []:
            name = requirements.requirement_name(str(spec))
            if name:
                names.add(requirements.normalize(name))
        poetry = data.get("tool", {}).get("poetry", {}).get("dependencies", {}) or {}
        for key in poetry:
            if key.lower() != "python":
                names.add(requirements.normalize(key))
    else:
        parser = configparser.ConfigParser(interpolation=None)
        try:
            parser.read_string(text)
        except configparser.Error as exc:
            return names, [make_finding("INVALID_MANIFEST", path, 0, f"invalid setup.cfg: {exc}")]
        raw = parser.get("options", "install_requires", fallback="")
        for line in raw.splitlines():
            name = requirements.requirement_name(line) if line.strip() else None
            if name:
                names.add(requirements.normalize(name))
    return names, findings


# --------------------------------------------------------------------------- import resolution


def _defines_extension(source: str) -> bool:
    """True when a setup.py source calls ``Extension(``.

    Parsed with ast when possible; a file that does not parse (for example Python 2) falls
    back to a text check for ``Extension(`` as a whole word.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError):
        return re.search(r"\bExtension\s*\(", source) is not None
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else ""
            if name == "Extension":
                return True
    return False


class _LocalIndex:
    """Answers whether a dotted module exists inside the repository.

    Besides the root, ``src/`` and the importing file's directory, a top-level name is local
    when a directory of that name (with or without ``__init__.py``) that holds at least one
    ``.py`` file somewhere beneath it, or a ``<name>.py`` module, exists anywhere in the scanned
    tree. A directory with no Python in it does not count, so it cannot hide a missing
    dependency. A submodule that exists only as a compiled extension or its source (``.c``,
    ``.so``, ``.pyd``) beside the package is not reported as broken. Directories in
    ``scan.IGNORED_DIRS`` and symlinked directories are not part of the tree. The tree is
    indexed once, when the object is built.
    """

    def __init__(self, root: str) -> None:
        self.root = root
        self.dirs: set[str] = set()  # repo-relative posix paths of directories
        self.modules: set[str] = set()  # repo-relative posix paths of .py files, without suffix
        self.parents: dict[str, set[str]] = {}  # top-level name -> parent dirs holding it
        self.native: set[str] = set()  # repo-relative paths, without suffix, of .c/.so/.pyd files
        self.c_extension = False  # a setup.py (any depth) defines Extension(, or any .c file exists
        setup_files: list[str] = []
        all_dirs: list[tuple[str, str]] = []  # (parent, name) of every directory
        py_dirs: set[str] = set()  # directories with a .py file at or below them
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            rel_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
            base = "" if rel_dir == "." else rel_dir
            dirnames[:] = sorted(
                d for d in dirnames if d not in scan.IGNORED_DIRS and not os.path.islink(os.path.join(dirpath, d))
            )
            for d in dirnames:
                all_dirs.append((base, d))
            for name in filenames:
                if name == "setup.py":
                    setup_files.append(os.path.join(dirpath, name))
                if name.endswith(".c"):
                    self.c_extension = True
                if name.endswith(".py") and len(name) > 3:
                    self.modules.add(f"{base}/{name[:-3]}" if base else name[:-3])
                    self.parents.setdefault(name[:-3], set()).add(base)
                    anc = base
                    while anc and anc not in py_dirs:
                        py_dirs.add(anc)
                        anc = anc.rpartition("/")[0]
                elif name.endswith((".c", ".so", ".pyd")):
                    stem = name.split(".")[0]
                    self.native.add(f"{base}/{stem}" if base else stem)
        for setup in setup_files if not self.c_extension else ():
            try:
                with open(setup, "rb") as fh:
                    text = fh.read().decode("utf-8", errors="replace")
            except OSError:
                continue
            if _defines_extension(text):
                self.c_extension = True
                break
        for base, d in all_dirs:
            rel = f"{base}/{d}" if base else d
            if rel in py_dirs:
                self.dirs.add(rel)
                self.parents.setdefault(d, set()).add(base)

    def note(self, reason: str) -> str:
        """The BROKEN_IMPORT reason, with the C-extension note when the repo may build one."""
        return f"{reason}; {C_EXTENSION_NOTE}" if self.c_extension else reason

    def _indexed(self, parent: str, parts: list[str]) -> bool:
        rel = "/".join(([parent] if parent else []) + parts)
        return rel in self.dirs or rel in self.modules or rel in self.native

    def _exists(self, base: str, parts: list[str]) -> bool:
        rel = os.path.join(base, *parts)
        return os.path.isfile(rel + ".py") or os.path.isdir(rel)

    def bases(self, file: str) -> list[str]:
        file_dir = os.path.join(self.root, *PurePosixPath(file).parent.parts)
        return [self.root, os.path.join(self.root, "src"), file_dir]

    def top_level(self, top: str, file: str) -> bool:
        return top in self.parents or any(self._exists(b, [top]) for b in self.bases(file))

    def resolves(self, dotted: str, file: str) -> bool:
        parts = dotted.split(".")
        if any(self._exists(b, parts) for b in self.bases(file)):
            return True
        return any(self._indexed(p, parts) for p in self.parents.get(parts[0], ()))

    def relative(self, file: str, level: int, module: str) -> bool:
        base = os.path.join(self.root, *PurePosixPath(file).parent.parts)
        for _ in range(level - 1):
            base = os.path.dirname(base)
        if not module:
            return os.path.isdir(base)
        return self._exists(base, module.split("."))


def _import_findings(
    refs: list[imports.ImportRef],
    path: str,
    index: _LocalIndex,
    declared: set[str],
    have_requirements_txt: bool,
) -> tuple[list[Finding], list[tuple[str, str]]]:
    """Findings for one file's imports, plus (dist, first_file) for missing dependencies."""
    table = requirements.load_packages_map()
    import_names = table["import_names"]
    renames = {requirements.normalize(k): requirements.normalize(v) for k, v in table["renames"].items()}
    declared_canon = {renames.get(d, d) for d in declared}
    findings: list[Finding] = []
    missing: list[tuple[str, str]] = []
    for ref in refs:
        if ref.level:
            if not index.relative(path, ref.level, ref.module):
                shown = "." * ref.level + ref.module
                findings.append(
                    make_finding(
                        "BROKEN_IMPORT",
                        path,
                        ref.line,
                        index.note(f"relative import {shown!r} does not resolve inside the repository"),
                    )
                )
            continue
        top = ref.module.split(".")[0]
        entry = imports.lookup(ref.module) or imports.lookup(top)
        if entry is not None and not ref.supported:
            entry = None  # a restricted entry cannot rewrite this use; reported as manual below
        if entry is not None:
            findings.append(
                make_finding(
                    "OUTDATED_IMPORT",
                    path,
                    ref.line,
                    f"{top} was removed or renamed in Python 3; use {entry['new']}",
                )
            )
        elif top in STDLIB:
            continue
        elif index.top_level(top, path):
            if not index.resolves(ref.module, path):
                findings.append(
                    make_finding(
                        "BROKEN_IMPORT",
                        path,
                        ref.line,
                        index.note(f"module {ref.module!r} not found in local package {top!r}"),
                    )
                )
        else:
            dist = requirements.normalize(import_names.get(top, top))
            if dist in declared_canon or requirements.normalize(top) in declared_canon:
                continue
            if ref.guarded:
                continue  # optional import behind try/except ImportError
            if top in imports.load_removed_modules():
                findings.append(
                    make_finding(
                        "UNKNOWN_IMPORT",
                        path,
                        ref.line,
                        f"{top!r} was removed in Python 3; {imports.load_removed_modules()[top]}",
                    )
                )
            elif top in import_names:
                findings.append(
                    make_finding(
                        "MISSING_DEPENDENCY",
                        path,
                        ref.line,
                        f"{top!r} is imported but {import_names[top]} is not declared in any manifest",
                        repair_class="AUTOMATIC" if have_requirements_txt else "MANUAL",
                    )
                )
                missing.append((import_names[top], path))
            else:
                findings.append(
                    make_finding(
                        "UNKNOWN_IMPORT",
                        path,
                        ref.line,
                        f"{top!r} is not stdlib, not in the repository and not declared; no offline mapping exists",
                    )
                )
    return findings, missing


# --------------------------------------------------------------------------- main entry


def autopsy(root: str | os.PathLike[str], *, node: bool = False) -> Report:
    """Diagnose a repository. Pure analysis: nothing is written.

    ``node`` enables package.json analysis (spec task 29); without it a package.json is
    reported as UNSUPPORTED_MANIFEST and nothing in it is checked.
    """
    root_str = os.fspath(root)
    scanned = scan.scan_repo(root_str)
    findings: list[Finding] = list(scanned.findings)
    if scanned.files == () and any(f.rule_id == "INVALID_REPO" for f in findings):
        return Report(sorted_findings(findings), (), project_types=(), coverage=())

    index = _LocalIndex(os.path.realpath(root_str))
    declared: set[str] = set()
    have_req_txt = any(PurePosixPath(p).parent.as_posix() == "." for p in scanned.paths("requirements"))

    # manifests first: declared dependencies feed import resolution
    for path in scanned.paths("requirements"):
        src, err = scan.read_source(root_str, path)
        if err:
            findings.append(err)
            continue
        _fixed, req_findings = requirements.fix_requirements(src.text, path)
        findings.extend(req_findings)
        declared |= requirements.declared_names(src.text)
    for path in scanned.paths("python-manifest"):
        src, err = scan.read_source(root_str, path)
        if err:
            findings.append(err)
            continue
        names, manifest_findings = _manifest_deps(path, src.text)
        declared |= names
        findings.extend(manifest_findings)
    for path in scanned.paths("node-manifest"):
        if not node:
            findings.append(
                make_finding(
                    "UNSUPPORTED_MANIFEST",
                    path,
                    0,
                    "package.json detected; Node.js analysis is not enabled, nothing was checked",
                )
            )
            continue
        src, err = scan.read_source(root_str, path)
        if err:
            findings.append(err)
            continue
        _fixed, node_findings = nodejs.fix_manifest(src.text, path)
        findings.extend(node_findings)

    sources: dict[str, scan.SourceFile] = {}
    for path in scanned.paths("python"):
        src, err = scan.read_source(root_str, path)
        if err:
            findings.append(err)
            continue
        sources[path] = src
        if PurePosixPath(path).name == "setup.py":
            declared |= _setup_py_requires(src.text)

    for path in sorted(sources):
        text = sources[path].text
        kind = py2parse.classify(text)
        analysis_source: str | None = None
        if kind == py2parse.PY3:
            analysis_source = text
        elif kind == py2parse.PY2:
            findings.extend(_python2_findings(text, path))
            result = codemods.apply_all(text, path, imports=False)
            if result.patch is not None:
                analysis_source = result.patch.after
            else:
                findings.extend(result.findings)
        else:
            line, msg = py2parse.python3_syntax_error(text) or (0, "invalid syntax")
            findings.append(
                make_finding("UNPARSEABLE", path, line, f"parses under neither Python 3 nor Python 2 grammar: {msg}")
            )
        if analysis_source is None:
            continue
        tree = ast.parse(analysis_source)
        file_findings, _missing = _import_findings(
            imports.collect_imports(tree), path, index, declared, have_req_txt
        )
        findings.extend(file_findings)

    findings.extend(_unsupported_findings(scanned))
    # one MISSING_DEPENDENCY per distribution: keep the first occurrence only
    findings = _dedupe_missing(findings)
    final = sorted_findings(findings)
    coverage = _coverage(scanned, node)
    return Report(
        findings=final,
        cause_of_death=cause_of_death(final),
        coverage=coverage,
        project_types=scanned.project_types,
    )


def _dedupe_missing(findings: list[Finding]) -> list[Finding]:
    seen: set[str] = set()
    kept: list[Finding] = []
    for f in sorted(findings, key=Finding.sort_key):
        if f.rule_id == "MISSING_DEPENDENCY":
            key = f.reason.split(" is imported", 1)[0]
            if key in seen:
                continue
            seen.add(key)
        kept.append(f)
    return kept


def _unsupported_findings(scanned: scan.ScanResult) -> list[Finding]:
    findings: list[Finding] = []
    for language, count in scanned.languages:
        if language in scan.ANALYZED_LANGUAGES:
            continue
        first = next(f.path for f in scanned.files if f.language == language)
        findings.append(
            make_finding(
                "UNSUPPORTED_LANGUAGE",
                first,
                0,
                f"{count} {language} file(s) detected; no analyzer exists, they were not checked",
            )
        )
    return findings


def _coverage(scanned: scan.ScanResult, node: bool = False) -> tuple[tuple[str, str, int], ...]:
    rows = [
        (lang, "ANALYZED" if lang in scan.ANALYZED_LANGUAGES else "UNSUPPORTED", count)
        for lang, count in scanned.languages
    ]
    node_manifests = len(scanned.paths("node-manifest"))
    if node_manifests:
        rows.append(("package.json", "ANALYZED" if node else "UNSUPPORTED", node_manifests))
    return tuple(sorted(rows))


def format_report(report: Report) -> str:
    """Human-readable, deterministic text rendering of an autopsy report."""
    lines = ["CAUSE OF DEATH"]
    if report.cause_of_death:
        lines.extend(f"  {cat}: {n}" for cat, n in report.cause_of_death)
    else:
        lines.append("  no failures detected by supported analyzers")
    lines.append("COVERAGE")
    lines.extend(f"  {lang}: {status} ({n} file(s))" for lang, status, n in report.coverage)
    lines.append("FINDINGS")
    for f in report.findings:
        loc = f"{f.file}:{f.line}" if f.line else f.file
        lines.append(f"  [{f.severity}] [{f.repair_class}] {f.rule_id} {loc} {f.reason}")
    return "\n".join(lines) + "\n"


def report_json(report: Report) -> str:
    return json.dumps(report.to_dict(), indent=2, sort_keys=True) + "\n"
