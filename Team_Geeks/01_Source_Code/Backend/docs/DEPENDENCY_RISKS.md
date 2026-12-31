# Open dependency risks

## Pillow CVE-2026-137940 (GHSA-rr9w-vmjp-9cg9)
Checked: 26 December 2026. Status: **open**. Pinned: `pillow==13.0.0`.

- What: integer division or modulo in `ImageMath` on mode "I" images can crash the process (denial of service).
- Fix: advisory databases name 13.1.0. PyPI's newest release on the check date was 13.0.0, so there is nothing to
  upgrade to.
- Exposure: a search of `app/` and `scripts/` found no use of `ImageMath`. Uploads go through `Image.open` and
  `ImageOps.exif_transpose` (`app/services/image_analyzer.py`). From this, the flaw is not reachable through the
  app's own code. This is a code search, not a security proof.
- CI: `pip-audit` is left without an ignore rule, so the `security` job keeps failing until a fix is released.
- Next step: when 13.1.0 or later is on PyPI, update `requirements.txt` and `constraints.txt`, rerun the tests and
  delete this entry. Do not add `ImageMath` on uploaded images before then.
