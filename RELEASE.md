# Grimoire 1.0.0

Grimoire is a deterministic software-archaeology engine. It diagnoses a dead Python repository (and, with `--node`, a `package.json`), repairs a copy of it from built-in rules and mapping tables, and can run the result to prove it is alive. It makes no network or LLM calls at runtime, has no runtime dependencies beyond the Python standard library, and never modifies the source repository.

## Install

Requires Python 3.11.

```
pip install .          # from a checkout; installs the `grimoire` command
pipx install .         # the same, isolated
```

Docker (hosted dashboard only, bundled samples):

```
docker build -t grimoire .
docker run --rm -p 8765:8765 grimoire
```

`python -m grimoire ...` works the same as `grimoire ...`.

## Usage

```
grimoire autopsy <repo> [--json] [--node]
grimoire revive  <repo> [--json] [--node] [--output DIR]
grimoire prove   <repo> [--json] [--node] [--output DIR] [--wheelhouse DIR] [--timeout SECONDS]
grimoire serve   [--mode hosted|local] [--host HOST] [--port PORT] [--wheelhouse DIR] [--samples-dir DIR]
```

- `autopsy` reads the repository and reports the Cause of Death. It writes nothing.
- `revive` repairs an isolated copy and reports the findings, the diff and a generated Dockerfile (text only, never built). `--output DIR` writes the revived copy to a new directory outside the repository.
- `prove` revives, then runs the result in a temporary virtualenv, installing only from a local wheelhouse with `pip --no-index`. Proof status is `ALIVE`, `STILL_DEAD`, `TIMED_OUT` or `UNVERIFIED`.
- `--node` turns on the `package.json` modernizer. Without it, Node files are not touched.
- `serve` starts the dashboard. Hosted mode (default) offers only the bundled samples and has no upload endpoint. Local mode also accepts a directory path or a zip upload, and binds to a loopback address only.

## Limits

- Python 3.11 only. Python 2 code is parsed with `lib2to3`, which is deprecated in 3.12 and removed in 3.13.
- Offline proof needs a wheelhouse. Without `--wheelhouse`, a project with third-party dependencies reports `UNVERIFIED`.
- The sample repositories and the wheelhouse are not in the wheel. A pip-installed `grimoire serve` needs `--samples-dir` (and `--wheelhouse` for proofs that install packages), or it lists no samples.
- JavaScript sources are never rewritten. With `--node`, only `package.json` is changed; JavaScript files are reported as unsupported (INFO).
- Local mode runs the repaired code in `prove` without a sandbox. Use it on your own code only. It refuses to bind a non-loopback host.
- Fixes come from fixed rules and small tables. Anything outside them is reported as a MANUAL finding and left unchanged.

## What the engine can fix

These are the rules with repair class AUTOMATIC. The tables are in `src/grimoire/data/`.

Python syntax (`src/grimoire/codemods/`, applied in a fixed order):

| Rule | Fix |
| --- | --- |
| `PRINT_STMT` | `print` statements (including `print >>f`) become `print()` calls |
| `EXCEPT_AS` | `except X, e` becomes `except X as e` |
| `RAISE_STMT` | Python 2 `raise` forms become Python 3 forms |
| `BACKTICKS` | backtick repr becomes `repr()` |
| `NE_OPERATOR` | `<>` becomes `!=` |
| `EXEC_STMT` | `exec code in ns` becomes an `exec()` call |
| `OCTAL_LITERAL` | `0755` becomes `0o755` |
| `STRING_PREFIX` | `ur"..."` loses the invalid `u` |
| `BUILTINS` | `xrange`, `raw_input`, `unicode`, `long`, `basestring` become `range`, `input`, `str`, `int`, `str` (skipped when the module binds the name itself) |
| `DICT_METHODS` | `has_key` becomes `in`; `iteritems`, `itervalues`, `iterkeys` become `items`, `values`, `keys` |

Imports (`imports.py`, `data/imports_map.json`): `OUTDATED_IMPORT` rewrites these Python 2 modules to their Python 3 names: `BaseHTTPServer`, `ConfigParser`, `Cookie`, `HTMLParser`, `Queue`, `SimpleHTTPServer`, `SimpleXMLRPCServer`, `SocketServer`, `StringIO`, `Tkinter`, `UserDict`, `__builtin__`, `anydbm`, `cPickle`, `cStringIO`, `commands`, `cookielib`, `copy_reg`, `htmlentitydefs`, `httplib`, `repr`, `thread`, `tkFileDialog`, `tkMessageBox`, `urllib2`, `urlparse`, `xmlrpclib`.

Python requirements (`requirements.py`, `data/packages_map.json`):

| Rule | Fix |
| --- | --- |
| `MISSING_DEPENDENCY` | adds a requirement for a known import name (for example `PIL` to `pillow`, `yaml` to `pyyaml`, `sklearn` to `scikit-learn`) that no manifest declares; 19 import names are known |
| `RENAMED_PACKAGE` | renames `beautifulsoup`, `bs4`, `cv2`, `mysql-python`, `pil`, `py-bcrypt`, `pycrypto`, `sklearn`, `yaml` to their current PyPI names |
| `REMOVED_PACKAGE` | drops `argparse`, `distribute`, `enum34`, `functools32`, `futures`, `importlib`, `ordereddict`, `pathlib`, `subprocess32`, `typing`, `unittest2`, `wsgiref` |
| `BAD_PIN` | replaces pins with no Python 3.11 build for `django`, `lxml`, `matplotlib`, `numpy`, `pandas`, `pillow`, `psycopg2`, `scipy` with a lower bound |
| `DUPLICATE_REQUIREMENT` | keeps the first of two identical requirements |
| `MALFORMED_REQUIREMENT` | comments out a line that cannot be parsed, with a note |

Node.js `package.json` (only with `--node`; `nodejs.py`, `data/node_map.json`):

| Rule | Fix |
| --- | --- |
| `NODE_RENAMED_PACKAGE` | aliases `coffee-script`, `jade`, `node-uuid` to `coffeescript`, `pug`, `uuid` with `npm:` so `require()` keeps working |
| `NODE_BAD_RANGE` | raises ranges that cannot resolve to a current release for `fsevents` and `lodash` |
| `NODE_ENGINE_OUTDATED` | replaces an `engines.node` range that excludes Node 18 and later with `>=18` |

Reported but never changed (MANUAL): `UNPARSEABLE`, `PATCH_REJECTED`, `BAD_ENCODING`, `UNREADABLE`, `BROKEN_IMPORT`, `UNKNOWN_IMPORT`, `INVALID_MANIFEST`, `UNSUPPORTED_LANGUAGE`, `UNSUPPORTED_MANIFEST`, `INVALID_REPO`, `SYMLINK_ESCAPE`, and `NODE_DEPRECATED_PACKAGE` (for `gulp-util`, `istanbul`, `left-pad`, `node-sass`, `request`, `request-promise`, `request-promise-native`, `tslint`, `uglify-es`).

## Benchmark

Measured on 8 small hand-written dead-project fixtures in `tests/benchmark/corpus/`, run with `python tests/benchmark/run_benchmark.py` (see [docs/STAGE6.md](docs/STAGE6.md)):

- 50 findings before revive, 3 after (2 of them above INFO severity).
- 7 of 8 fixtures have zero non-INFO findings after revive.
- The remaining findings are in `08-node-build`: `request` and `node-sass` (MANUAL, deprecated upstream) and one INFO note that a JavaScript file was not checked.
- The first run (before table expansion) had 50 findings before, 7 after, and 6 of 8 clean. The gaps it showed were filled with 4 import entries (`UserDict` only for the name `UserDict`). No Node table entry was added.

These numbers describe 8 fixtures. They are not a claim about real-world repositories.

## Tag

The release commit is prepared. The `v1.0.0` tag is created after `pytest -q` and `node --test tests/frontend/` pass and the branch is merged or approved. It has not been created yet. Command:

```
git tag -a v1.0.0 -m "Grimoire 1.0.0"
```
