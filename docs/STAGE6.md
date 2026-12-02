# Stage 6: ship it

## Coverage benchmark (tasks 34 and 35)

`tests/benchmark/corpus/` holds 8 small original dead-project fixtures. Each uses different real problems:

| Fixture | Problems it exercises |
| --- | --- |
| 01-wordcount | `print` statements and `print >>`, `except X, e`, `dict.has_key`, `raw_input`, `xrange` |
| 02-fetcher | `urllib2`, `urlparse`, `cookielib`, `except X, e` |
| 03-confserver | `ConfigParser.SafeConfigParser`, `SocketServer`, `BaseHTTPServer`, `Queue` |
| 04-report | `StringIO`, `cStringIO`, `iteritems`, `has_key`, `unicode`, `long` |
| 05-imagetool | old pins `PIL==1.1.7` and `numpy==1.8.0` |
| 06-mlscript | `exec ... in`, backticks, `<>`, octal literal, `sklearn` and `scipy==0.14.0` pins |
| 07-guitool | `Tkinter` plus `tkMessageBox`, `tkFileDialog`, `UserDict`, `SimpleXMLRPCServer`; dead requirement lines (`argparse`, `futures`, `ordereddict`, a duplicate) |
| 08-node-build | `package.json` with `coffee-script`, `node-uuid`, `request`, `node-sass`, `phantomjs`, an old `engines.node` |

The fixtures are original text written for this benchmark. The runner copies each one to a temporary directory before calling `revive`, and a test checks that the corpus is byte-identical afterwards. The `corpus` directory is in `norecursedirs` in `pytest.ini` so pytest never collects the Python 2 files.

Reproduce with:

```
python tests/benchmark/run_benchmark.py
```

The runner calls `grimoire.revive.revive(path, node=True)` and compares `Report.before_findings` with `Report.findings`. "Non-INFO after" is the count that decides whether a fixture is clean (it is the same filter the validation step uses). A test (`tests/benchmark/test_benchmark.py`) fails if the block under "After table expansion" differs from the runner output.

### Before table expansion (first run, commit "add coverage benchmark")

This is the recorded output of the runner before any table entry was added. It is history, so no test compares it with the current runner.

| Fixture | Findings before | Findings after | Non-INFO after | Before AUTOMATIC/MANUAL | After AUTOMATIC/MANUAL |
| --- | --- | --- | --- | --- | --- |
| 01-wordcount | 7 | 0 | 0 | 7/0 | 0/0 |
| 02-fetcher | 6 | 0 | 0 | 6/0 | 0/0 |
| 03-confserver | 5 | 0 | 0 | 5/0 | 0/0 |
| 04-report | 6 | 0 | 0 | 6/0 | 0/0 |
| 05-imagetool | 4 | 0 | 0 | 4/0 | 0/0 |
| 06-mlscript | 7 | 0 | 0 | 7/0 | 0/0 |
| 07-guitool | 10 | 4 | 4 | 6/4 | 0/4 |
| 08-node-build | 5 | 3 | 2 | 2/3 | 0/3 |
| **Total** | 50 | 7 | 6 | | |

Fixtures with zero non-INFO findings after revive: 6 of 8.

Findings left after revive:

| Fixture | Rule | Severity | Class | Location | Reason |
| --- | --- | --- | --- | --- | --- |
| 07-guitool | UNKNOWN_IMPORT | WARNING | MANUAL | app.py:2 | 'tkMessageBox' is not stdlib, not in the repository and not declared; no offline mapping exists |
| 07-guitool | UNKNOWN_IMPORT | WARNING | MANUAL | app.py:3 | 'tkFileDialog' is not stdlib, not in the repository and not declared; no offline mapping exists |
| 07-guitool | UNKNOWN_IMPORT | WARNING | MANUAL | app.py:4 | 'UserDict' is not stdlib, not in the repository and not declared; no offline mapping exists |
| 07-guitool | UNKNOWN_IMPORT | WARNING | MANUAL | app.py:5 | 'SimpleXMLRPCServer' is not stdlib, not in the repository and not declared; no offline mapping exists |
| 08-node-build | UNSUPPORTED_LANGUAGE | INFO | MANUAL | index.js:0 | 1 javascript file(s) detected; no analyzer exists, they were not checked |
| 08-node-build | NODE_DEPRECATED_PACKAGE | WARNING | MANUAL | package.json:10 | request is deprecated upstream with no drop-in replacement; use fetch or undici; left unchanged, needs human review |
| 08-node-build | NODE_DEPRECATED_PACKAGE | WARNING | MANUAL | package.json:14 | node-sass is deprecated upstream; use sass; left unchanged, needs human review |

### Table expansion (task 35)

Only gaps the benchmark showed were filled. Each entry has its own test in `tests/unit/test_benchmark_tables.py`.

| Table | Entry added | Benchmark evidence |
| --- | --- | --- |
| `imports_map.json` | `tkMessageBox` -> `tkinter.messagebox` | 07-guitool: UNKNOWN_IMPORT at app.py:2 |
| `imports_map.json` | `tkFileDialog` -> `tkinter.filedialog` | 07-guitool: UNKNOWN_IMPORT at app.py:3 |
| `imports_map.json` | `UserDict` -> `collections` (`UserDict.UserDict` -> `collections.UserDict`) | 07-guitool: UNKNOWN_IMPORT at app.py:4 |
| `imports_map.json` | `SimpleXMLRPCServer` -> `xmlrpc.server` | 07-guitool: UNKNOWN_IMPORT at app.py:5 |
| `node_map.json` | rename `phantomjs` -> `phantomjs-prebuilt@^2.1.16` | 08-node-build declares `phantomjs` and the first run reported no finding for it (a silent gap) |

#### The `phantomjs` node_map entry

This entry was added because the benchmark fixture `08-node-build` declares `phantomjs` and the first run reported nothing for it. That was a silent gap: the engine said nothing about a package that is no longer installable under that name. The benchmark measured only the gap (no finding). It did not measure the rename itself. The mapping `phantomjs` -> `phantomjs-prebuilt@^2.1.16` comes from general package knowledge (the project was republished on npm as `phantomjs-prebuilt`), not from a measured finding, and the engine cannot check it offline. The unit test only pins the table value and the resulting `npm:` alias.

`packages_map.json`: no entry added. Every Python requirement problem in the fixtures (`PIL`, `sklearn`, `argparse`, `futures`, `ordereddict`, old `numpy` and `scipy` pins, duplicates) was already handled, so the benchmark showed nothing missing.

The other Node findings in 08-node-build (`request`, `node-sass`) were already in the table. Their entries are `deprecated` entries, which stay MANUAL on purpose.

### After table expansion

The finding counts before revive differ from the first run because the new entries make the engine detect more (the four 07-guitool imports changed from MANUAL to AUTOMATIC, and `phantomjs` is now a finding in 08-node-build).

<!-- benchmark:begin -->
| Fixture | Findings before | Findings after | Non-INFO after | Before AUTOMATIC/MANUAL | After AUTOMATIC/MANUAL |
| --- | --- | --- | --- | --- | --- |
| 01-wordcount | 7 | 0 | 0 | 7/0 | 0/0 |
| 02-fetcher | 6 | 0 | 0 | 6/0 | 0/0 |
| 03-confserver | 5 | 0 | 0 | 5/0 | 0/0 |
| 04-report | 6 | 0 | 0 | 6/0 | 0/0 |
| 05-imagetool | 4 | 0 | 0 | 4/0 | 0/0 |
| 06-mlscript | 7 | 0 | 0 | 7/0 | 0/0 |
| 07-guitool | 10 | 0 | 0 | 10/0 | 0/0 |
| 08-node-build | 6 | 3 | 2 | 3/3 | 0/3 |
| **Total** | 51 | 3 | 2 | | |

Fixtures with zero non-INFO findings after revive: 7 of 8.

Findings left after revive:

| Fixture | Rule | Severity | Class | Location | Reason |
| --- | --- | --- | --- | --- | --- |
| 08-node-build | UNSUPPORTED_LANGUAGE | INFO | MANUAL | index.js:0 | 1 javascript file(s) detected; no analyzer exists, they were not checked |
| 08-node-build | NODE_DEPRECATED_PACKAGE | WARNING | MANUAL | package.json:10 | request is deprecated upstream with no drop-in replacement; use fetch or undici; left unchanged, needs human review |
| 08-node-build | NODE_DEPRECATED_PACKAGE | WARNING | MANUAL | package.json:14 | node-sass is deprecated upstream; use sass; left unchanged, needs human review |
<!-- benchmark:end -->

Only the numbers above were measured. No other coverage claim is made: 8 hand-written fixtures say nothing about real-world repositories.
