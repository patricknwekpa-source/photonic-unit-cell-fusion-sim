# Zenodo release checklist

**Status:** release v0.4.0 (commit 9d00f1d) was archived on Zenodo with DOI 10.5281/zenodo.25345209; the DOI is recorded in README.md and CITATION.cff.

Before release, confirm that `.zenodo.json` is valid JSON and matches
`CITATION.cff`: title, author, license MIT, and version 0.4.0.

Maintainer browser steps:

1. Sign in at https://zenodo.org with GitHub.
2. Open https://zenodo.org/account/settings/github/ and enable
   `patricknwekpa-source/photonic-unit-cell-fusion-sim`.
3. On GitHub, create a release with a new tag `v0.4.0` targeting `main`,
   title `v0.4.0`.

After Zenodo mints the DOI, record it in `README.md` with a Zenodo DOI badge
directly under the title, in `CITATION.cff` with the real DOI and
`date-released` updated to the release date, and replace step 5 of
`docs/replication/REPLICATION_WORKFLOW.md` with the real DOI. Until Zenodo
assigns the real DOI, do not add it to tracked files.

The DOI is assigned by Zenodo and must never be guessed or placeholdered in
tracked files.
