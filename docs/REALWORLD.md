# Real-world results

Three public Python 2 repositories were run through the engine to see how it behaves outside the bundled samples. No code from these repositories is stored here, only SHAs, commands and counts.

Platform: Linux, Python 3.11. Windows was not measured here.

## Repositories

| Repository | URL | SHA |
|---|---|---|
| Programming-Collective-Intelligence | https://github.com/arthur-e/Programming-Collective-Intelligence | `569521d6b5b7a5b41950cca165920cc2732a4018` |
| Mining-the-Social-Web | https://github.com/ptwobrussell/Mining-the-Social-Web | `994a6d5c48e90d6c9c6ea942d775d823722fef88` |
| pycrypto | https://github.com/dlitz/pycrypto | `65b43bd4ffe2a48bdedae986b1a291f5a2cc7df7` |

How the sources were obtained in this measurement: `git clone` and `git fetch --depth 1 origin <sha>` failed in the sandbox (the proxy answered "repository not found"). The exact SHAs were downloaded as `codeload.github.com` tarballs and unpacked. The content is the same commit, but these runs are not git clones. The optional script `tests/benchmark/run_realworld.py` tries git first and falls back to a codeload tarball; it skips a repository if both fail.

## Commands

For each repository `<repo>`:

```
python -m grimoire autopsy <repo> --json
python -m grimoire revive <repo> --output <out> --json
python -m grimoire autopsy <out> --json
python -m compileall -q -x '\.grimoire-backup' <out>
```

Compile results count `.py` files under `<out>` excluding `.grimoire-backup`, and count files reported by `compileall -q` as errors.

BEFORE is the engine at main `1dec086` (before Stage 7). AFTER is this branch after the Stage 7 items (local module resolution anywhere in the tree, `pysqlite2` rename, `hashlib` guidance for `md5` and `sha`).

## Results

Findings are reported as autopsy of the source ("pre") and autopsy of the revived output ("post").

| Repository | Before pre -> post | After pre -> post | Compiles before | Compiles after |
|---|---|---|---|---|
| Programming-Collective-Intelligence | 121 -> 19 | 121 -> 15 | 29/29 | 29/29 |
| Mining-the-Social-Web | 614 -> 210 | 587 -> 183 | 96/96 | 96/96 |
| pycrypto | 530 -> 414 | 135 -> 19 | 128/129 | 128/129 |

Compile counts are compiled files over total `.py` files.

### Per-rule counts (pre -> post)

Programming-Collective-Intelligence

| Rule | Before | After |
|---|---|---|
| PRINT_STMT | 62 -> 0 | 62 -> 0 |
| OUTDATED_IMPORT | 12 -> 0 | 16 -> 0 |
| RAISE_STMT | 11 -> 0 | 11 -> 0 |
| DICT_METHODS | 11 -> 0 | 11 -> 0 |
| BUILTINS | 3 -> 0 | 3 -> 0 |
| EXCEPT_AS | 3 -> 0 | 3 -> 0 |
| UNKNOWN_IMPORT | 17 -> 17 | 13 -> 13 |
| MISSING_DEPENDENCY | 2 -> 2 | 2 -> 2 |

Mining-the-Social-Web

| Rule | Before | After |
|---|---|---|
| PRINT_STMT | 279 -> 0 | 279 -> 0 |
| EXCEPT_AS | 73 -> 0 | 73 -> 0 |
| OUTDATED_IMPORT | 35 -> 0 | 35 -> 0 |
| DICT_METHODS | 13 -> 0 | 13 -> 0 |
| BUILTINS | 4 -> 0 | 4 -> 0 |
| UNKNOWN_IMPORT | 206 -> 206 | 179 -> 179 |
| MISSING_DEPENDENCY | 3 -> 3 | 3 -> 3 |
| UNSUPPORTED_LANGUAGE | 1 -> 1 | 1 -> 1 |

pycrypto

| Rule | Before | After |
|---|---|---|
| UNKNOWN_IMPORT | 407 -> 407 | 2 -> 2 |
| BROKEN_IMPORT | 0 -> 0 | 10 -> 10 |
| OCTAL_LITERAL | 54 -> 1 | 54 -> 1 |
| BUILTINS | 33 -> 3 | 33 -> 3 |
| PRINT_STMT | 21 -> 0 | 21 -> 0 |
| RAISE_STMT | 4 -> 0 | 4 -> 0 |
| DICT_METHODS | 4 -> 0 | 4 -> 0 |
| EXCEPT_AS | 2 -> 0 | 2 -> 0 |
| OUTDATED_IMPORT | 2 -> 0 | 2 -> 0 |
| UNSUPPORTED_LANGUAGE | 2 -> 2 | 2 -> 2 |
| PATCH_REJECTED | 1 -> 1 | 1 -> 1 |

## Reference numbers from the request

The requester measured the same engine (main, before PR #10) with the same commands.

| Repository | Reference findings | Reference compile |
|---|---|---|
| Programming-Collective-Intelligence | 121 -> 19 | 29/29 |
| Mining-the-Social-Web | 614 -> 210 | 96/96 |
| pycrypto | 530 -> 414 | 128/129 |

The requester's Windows autopsy of Programming-Collective-Intelligence also gave 121 (SYNTAX 90, IMPORT 29, DEPENDENCY 2, in the labels of that run). Windows was not re-measured here.

My BEFORE measurements match all reference numbers exactly (findings and compile results), including pycrypto's 407 UNKNOWN_IMPORT before and after, of which 405 are for `Crypto`.

## What changed between before and after

- pycrypto: 405 of the UNKNOWN_IMPORT findings were false alarms. `Crypto` is the repository's own package under `lib/Crypto/`. With local modules resolved anywhere in the scanned tree they are gone, and 2 UNKNOWN_IMPORT remain (`md5` in `lib/Crypto/Hash/MD5.py` and `sha` in `lib/Crypto/Hash/SHA1.py`, both with `hashlib` guidance).
- pycrypto, new category: 10 BROKEN_IMPORT findings appear that were not reported before. They are imports of compiled C extensions that exist only as `.c` sources and have no `.py` file (for example `Crypto.Util.strxor`, `Crypto.Hash.RIPEMD160`, `Crypto.Random.OSRNG.winrandom`). They were previously hidden inside the 407 UNKNOWN_IMPORT. A submodule whose `.c`, `.so` or `.pyd` file sits beside the package is not reported, but in pycrypto the C sources are in the top-level `src/` directory, not next to `lib/Crypto`, so these 10 are still reported (ERROR, MANUAL). This is a new, more precise label for existing problems, not a regression: the compile result is unchanged at 128/129. The 10 findings are in the importing files `PKCS1_OAEP.py`, `blockalgo.py`, `CMAC.py`, `HMAC.py`, `RIPEMD.py`, `KDF.py`, `SelfTest/Cipher/common.py`, `SelfTest/Hash/common.py`, `PKCS1_PSS.py` and `Util/winrandom.py`.
- Mining-the-Social-Web: UNKNOWN_IMPORT drops 206 -> 179 in the source. A directory only counts as local when it holds a `.py` file beneath it, so the empty `linkedin` directory does not hide `import linkedin` (lines 6 and 7 of `python_code/linkedin__get_connections.py`); an earlier measurement that counted empty directories gave 177 plus 1 BROKEN_IMPORT. The remaining 179 are third-party packages that are not installed (couchdb, twitter, nltk, redis, prettytable, BeautifulSoup, networkx and similar).
- Programming-Collective-Intelligence: UNKNOWN_IMPORT drops 17 -> 13 and OUTDATED_IMPORT rises 12 -> 16, which matches the `pysqlite2` imports now being renamed to `sqlite3` automatically. Post-revive findings go 19 -> 15. The remaining 13 are packages such as feedparser, svmc, BeautifulSoup and pylab, plus 2 MISSING_DEPENDENCY (PIL, numpy).
- Python-2 syntax findings (print, except, raise, dict methods, builtins, octal literals) are unchanged by Stage 7 and are repaired as before.

## Known remaining issue

pycrypto `lib/Crypto/Util/py21compat.py`, line 43: PATCH_REJECTED with "cannot assign to True". The original file is kept, so the file does not compile (this is the single 128/129 failure; for example, `0L` at line 71 is a Python 2 only literal). BUILTINS 3 and OCTAL_LITERAL 1 in the post counts come from the same situation. This is reported and not fixed here.

## Optional script

`tests/benchmark/run_realworld.py` fetches the three repositories at these SHAs (git first, codeload tarball fallback, skipping a repository if both fail), runs the commands above and prints a table of the After columns only (not the full layout above). It was executed once at commit 09d7456 on Linux, and its After numbers matched this document (PCI 121 -> 15 29/29, MtSW 587 -> 183 96/96, pycrypto 135 -> 19 128/129). It is skipped when there is no network and is not run in CI.
