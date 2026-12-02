# Stage 7 proposal: generate requirements.txt from MISSING_DEPENDENCY findings

Status: proposal only. No code changes. The decision to build it is yours.

## Problem

`autopsy` reports `MISSING_DEPENDENCY` when a project imports a third-party package that is in
`import_names` (`src/grimoire/data/packages_map.json`) but is not declared in any manifest.
Unguarded imports only; `try/except ImportError` imports are skipped. The finding's
`repair_class` is set in `_import_findings` (`src/grimoire/autopsy.py`):

- `AUTOMATIC` if the project has a `requirements.txt`.
- `MANUAL` if it does not.

`revive` (`src/grimoire/revive.py`) acts only on the `AUTOMATIC` case. It collects the distribution
names from those findings and calls `requirements.add_requirements`, which appends bare, sorted,
not-yet-declared names to the existing `requirements.txt`. With no `requirements.txt`, nothing is
written and the finding stays `MANUAL` after revive.

Trial evidence (`docs/REALWORLD.md`):

- Programming-Collective-Intelligence: 2 findings, `PIL` and `numpy`. Both stay after revive.
- MtSW: 3 findings, unchanged by revive.

Mapping from the table: `PIL` -> `pillow`, `numpy` -> `numpy`, `dateutil` -> `python-dateutil`,
`django` -> `django`.

## Proposed behavior

When no `requirements.txt` exists and there are `MISSING_DEPENDENCY` findings, `revive` would
create one in the revive output copy only (never in the source tree):

- Content comes only from the `import_names` table. Distribution names are de-duplicated and
  sorted by normalized name, one bare name per line.
- Output is deterministic: the same input gives the same file.
- The findings become `AUTOMATIC` in this case, so the report shows them as repaired.
- The generated file goes through the existing `requirements.fix_requirements` pass like any other.

## Open questions

1. **Version pins.** Unpinned names (what `add_requirements` does today) or the table's version
   floors? The table has floors only for the `outdated` section (for example numpy `>=1.23.2`,
   pillow `>=9.3.0`), not for every package. Options: unpinned everywhere; floors where the table
   has one; or no pins and a note in the report.
2. **Offline rule.** Grimoire does not query an index. A generated name is a guess from import
   name to distribution, and nothing checks that it exists or installs on the target Python.
   Should the output be marked unverified unless a wheelhouse is supplied, and should the
   report say so?
3. **Never overwrite an existing file.** The proposal only creates a file when none exists.
   If the project already has one, keep today's behavior (append missing names, which is
   idempotent). Alternatives: write `requirements.generated.txt` beside it, or report only.
   Related: manifests such as `pyproject.toml` or `setup.py` count as declared in autopsy, so
   the "none exists" test must match what autopsy considers a manifest.
4. **Repair class.** Today `MANUAL` means "no `requirements.txt`". Generating the file would
   change that mapping and make the class depend on a revive option. Should this be opt-in
   (a flag) so default `revive` output stays unchanged?
5. **Not covered.** `UNKNOWN_IMPORT` (names absent from the table, such as feedparser or
   BeautifulSoup) would still need manual handling. Extending the table is a separate change.

## Decision needed

Build it, build it opt-in, or leave as is. If built, questions 1 and 3 are the ones that change
the design.
