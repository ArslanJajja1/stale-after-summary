# Step 10 (release) review: artifact, reproducibility and final pre-publication read

Reviewer role: artifact/reproducibility reviewer and final reader. Branch `step-10` at `b1e1c62`,
compared with `main`. Reviewed on 2026-12-15. No repository file was changed. All unpacking,
builds and reruns were done in the scratchpad folder only. `.env` was not opened. No paid call was made.

## Summary and verdict

The release mostly works. I followed the README's free reproduction path in a fresh clone with a
fresh virtual environment (Python 3.14.5, packages from `requirements.txt`) and the published zip.
The three label tables, `results.json` (SHA-256 `22d9affd…`, the Step 9 value), `results.md` and
`error_sample.json` came out byte-identical. All 8 LaTeX tables match apart from CR/LF line
endings. The 3 result-figure PDFs differ only in `/CreationDate`, and all 144 tests pass.

The zip on disk is the published file (MD5 equals Zenodo's checksum; SHA-256 equals the documented
value). Its `MANIFEST.sha256` matches all 16,188 files, with none missing and none extra. It holds no
API keys, e-mail addresses, local paths or OpenRouter generation IDs. The arXiv package compiles on
its own (23 pages, no errors, no undefined references after a third pass). It contains nothing
sensitive. `CITATION.cff` is valid against CFF 1.2.0.

Some problems should be fixed before the arXiv posting:

- **Reference A name not removed.** The name-removal step for reference A is incomplete. The
  published zip still attributes all 208 reference-A labels to a named person.
- **Zenodo creators.** The Zenodo record lists only one of the two authors.
- **Data card statements.** Several statements in the data card and the paper are not accurate:
  - one fixed provider per model;
  - the filler served by Fireworks;
  - every number recomputable.
- **Wrong DOI if fixed after posting.** The paper cites the *version* DOI. If a corrected Zenodo v2
  is published after the arXiv posting, the paper will point to the flawed v1. This is why the zip
  issue counts as Must fix now rather than later.

**Verdict: not ready to post. Fix M1–M3 first (about an hour of work plus a Zenodo v2 upload),
then post.** The Should fix items are real but can go in the same pass.

---

## Must fix (blocks posting)

### M1. Reference A labels still carry a personal name in every label record (published zip)

- **Where:**
  - `judge_validation/labelling/hand_labels_b688e0d77af896d7_2026-12-110933.json` inside
    `release/stale-after-summary-runs-v1.zip` (Zenodo v1);
  - the cause is `scripts/package_release.py:62-65`.
- **Evidence:**
  - The script rewrites only the top-level `labeler` field.
  - Each of the 208 per-label records still has `"who": "Arslan Haroom"` (`grep -o '"who": "[^"]*"' … | uniq -c` → `208 "who": "Arslan Haroom"`).
- **Why it matters:**
  - `docs/step10_release.md:36-37` says the change "removes a personal name", and it does not.
  - The data card (`docs/DATA_RELEASE.md:51-53, 72-74`) and the paper (Sec. 4.6, App. B item 8, App. C) say reference A is *AI labels made with Claude Opus 5.5*. The raw file attributes each label to a named person, with a misspelt surname. That invites exactly the provenance question that deviation 19 was written to answer.
  - Apart from the author line of the data card, this is the only place in the archive where a person's name appears.
- **Fix:**
  1. In `content()`, also set `labels[*]["who"]` to the same description. Better: drop `who` entirely and say so in the data card's "Changes made for the release".
  2. Add the authors' names, case-insensitive, to the `BAD` patterns so that the script refuses to build if a name is left.
  3. Rebuild and publish **Zenodo v2**.
  4. Update the "Changes" section and record the new SHA-256 in `docs/step10_release.md` and `PROJECT_LOG.md`.
  5. In the paper footnote (`paper/main.tex:30`, `\zenodoDOI`), `README.md:8` and `CITATION.cff:15`, cite either the v2 DOI or the **concept DOI `10.5281/zenodo.25233726`**, which always resolves to the latest version.

### M2. Zenodo record lists only one creator

- **Where:** Zenodo record 25233727 metadata (`https://zenodo.org/api/records/25233727`).
- **Evidence:**
  - The record has `"creators": [{"name": "Haroon, Muhammad Arslan", "affiliation": "University of Central Punjab"}]`.
  - Anam Mustaqeem is missing.
  - The paper, `LICENSE`, `CITATION.cff` and the data card all list both authors.
  - The DataCite citation generated for the DOI therefore omits the co-author.
- **Fix:**
  - Edit the record's metadata on Zenodo. A metadata edit does not need a new version, but do it on v2 if M1 creates one.
  - Add "Mustaqeem, Anam" with the same affiliation, using the same string as the paper ("FOIT, University of Central Punjab, Lahore, Pakistan").
  - While editing, add related identifiers:
    - `isSupplementTo` → the GitHub repository (and, later, the arXiv ID);
    - `isDocumentedBy` → the paper.

### M3. The GitHub default branch does not yet carry the release, but the published DOI already points there

- **Where:** `https://github.com/ArslanJajja1/stale-after-summary` (public, default branch `main`).
- **Evidence:**
  - The GitHub API reports `license: None`.
  - `main` still has the Step 9 README ("Work in progress"), with no `LICENSE`, no `CITATION.cff` and no reproduction steps.
  - The Zenodo description sends readers to this repository for "the benchmark … the prompts and all code".
- **Fix:**
  - Merge `step-10` into `main` before posting to arXiv. This is part of approval, but it is time-critical because the DOI is already live.
  - Also create a proper code release: see S6.

---

## Should fix

### S1. README reproduction commands install into a venv, then run with the system Python

- **Where:** `README.md:52-58`.
- **Evidence:**
  - `python -m venv .venv && .venv/bin/pip install -r requirements.txt` is followed by plain `python scripts/...`.
  - Without activation, the scripts run under the system interpreter. On a clean machine they fail on `import yaml` and other imports.
  - On Windows the path is `.venv\Scripts\...` (noted only for pip).
  - `runs/` does not exist in a fresh clone (verified: `ls runs` → no such directory), so "move … to runs/experiment" needs a `mkdir runs` first.
- **Fix:** Write the steps as:
  ```bash
  python -m venv .venv
  source .venv/bin/activate          # Windows: .venv\Scripts\activate
  pip install -r requirements.txt
  mkdir -p runs && unzip stale-after-summary-runs-v1.zip && mv stale-after-summary-runs-v1/experiment runs/experiment
  ```
  Then add one line saying how to check the result: `git diff --ignore-cr-at-eol paper/tables` shows no changes, and `results.json` has SHA-256 `22d9affd…`.
- **Same problem in the data card:** `docs/DATA_RELEASE.md:57-66` uses `pip install` without any environment. Fix it in v2.

### S2. Software versions are not stated or pinned

- **Where:** `requirements.txt:1-9`, `README.md:62-65`, `docs/DATA_RELEASE.md:55-68`.
- **Evidence:**
  - Every Python dependency is `>=`.
  - My fresh install already resolved different versions from the authors' `.venv`:
    - `openai` 3.69.1 vs 3.66.0;
    - `PyYAML` 6.0.5 vs 6.0.4.
  - `openai>=1.40` spans two major versions.
  - R 4.6.2 and lme4 2.1.0 are recorded only in `PROJECT_LOG.md:843-844`, not in the README, the data card or the paper.
  - The Python version used for the reproduction check (3.14) is in `docs/step10_release.md:47` only.
- **Fix:**
  - Add a `requirements-lock.txt` (output of `pip freeze` from the environment that produced the paper).
  - State "tested with Python 3.14.5, R 4.6.2, lme4 2.1.0, MiKTeX pdfTeX 1.40.28" in the README and the data card.
  - Optionally add an `renv.lock` or a one-line `sessionInfo()` dump.
  - Mention that the R refit takes about an hour (`runs/step8_R_main.log`: H4 1,343 s, main model 1,314 s).

### S3. "Every number in the paper can be recomputed" is not true as documented

- **Where:** `docs/DATA_RELEASE.md:8` and `:20`, `README.md:47`.
- **Evidence:**
  - **Not in the archive:** `runs/step6_length` (1.3 MB) and `runs/checks` (0.8 MB).
    - Appendix B item 9 reports "about 42 of 57 summaries then fell within the range". That number comes from the Step 6 length test in `runs/step6_length` (`PROJECT_LOG.md:579`), which cannot be recomputed from the release.
  - **Documented steps cover only part of the paper:** the README and data card steps cover `runs/experiment` only.
    - Table 10 (judge validation) needs `judge_validation/` → `runs/judge_validation` plus `scripts/analyze_judge_validation.py`.
    - Table 11 (pilot) needs `pilot/` → **`runs/step6_pilot`** plus `scripts/score_results.py --out step6_pilot`.
    - The zip renames `step6_pilot` to `pilot` (`scripts/package_release.py:37`), but every script expects `runs/step6_pilot` (`scripts/power_analysis.py:4`, `scripts/score_results.py`). Neither document gives this mapping.
  - **`results.json` is not the whole paper:** it holds neither the Table 10 nor the Table 11 numbers.
- **Fix:**
  - Add `runs/step6_length` (and `runs/checks`, if any number in the paper depends on it) to v2.
  - Document the folder mapping (`pilot/` → `runs/step6_pilot`, `judge_validation/` → `runs/judge_validation`) and the commands for Tables 10–11.
  - Alternatively, soften the claim to "every number in Sections 5–7 and Appendix E".

### S4. "One fixed provider per model" is false for the filler, and per-call records hold aliases, not dated versions

- **Where:**
  - `paper/sections/appendix.tex:272-273` ("All calls went through OpenRouter on one fixed provider per model; prices, providers and model versions are recorded with every call");
  - `docs/DATA_RELEASE.md:35-36` ("Each model was served by one fixed provider") and `:48` (Filler → "Fireworks");
  - `docs/DATA_RELEASE.md:16` ("metadata of every call (model version, …)").
- **Evidence:**
  - From the released `spend.jsonl`, `tencent/hy4-flash` (filler, all on 2026-12-10) went to:
    - Fireworks: 7,190 calls;
    - **DeepInfra: 426**;
    - **Tencent: 52**;
    - **Pearl Research: 10**.
  - Step 4 tier and host checks on 2026-12-10 also hit several hosts (for example Haiku on "Claude Platform on AWS" ×8, and GLM-5.3 on 11 hosts besides Together).
  - From 2026-12-11 onwards every model has exactly one provider, so the claim holds for the study runs.
  - The per-call field is `model_resolved` (for example `anthropic/claude-haiku-5.5`), the alias, not the dated version. Dated versions live only in `configs/experiment.yaml`.
  - `configs/generation.yaml:36-50` sets no provider for the filler.
- **Fix:**
  - Paper App. D: "All experiment calls (compactors, reader, judge, reference labels) used one fixed provider per model; the filler was routed by OpenRouter across four hosts. The provider and the served model ID are recorded with every call; dated versions were checked before each run."
  - Data card: change the filler row to "Fireworks (94%), DeepInfra, Tencent, Pearl Research", and change "model version" to "model ID served".

### S5. Licensing of the repository is ambiguous, and third-party prompt licences are not complied with

- **Where:** `LICENSE:1-3`, `README.md:88-97`, `prompts/production/SOURCES.md:6-11`, `CITATION.cff:17`.
- **Evidence:**
  - **Root `LICENSE`:** it is a bare MIT text over the whole repository, with no carve-outs. Once merged, GitHub will show "MIT" for everything, including:
    - `data/` (stated as CC BY 4.0);
    - `prompts/production/` (third-party).
  - **Apache-2.0 prompts (Codex CLI, Gemini CLI):** Apache-2.0 §4(a) and (c) require a copy of the licence and the upstream copyright notices. The prompt files have no header, and the repository has no Apache-2.0 text.
  - **MIT prompt (Anthropic SDK):** the MIT licence requires its copyright and permission notice, which is missing.
  - **Anthropic API prompt:** it is quoted documentation text under no licence. README line 95-97 rightly says "quoted", but the root MIT `LICENSE` still appears to cover it.
  - **`CITATION.cff`:** it says `license: MIT` only.
- **Fix:**
  - Add a short preamble to `LICENSE` (or a `LICENSES/` folder with `NOTICE`):
    - code: MIT;
    - `data/`: CC BY 4.0;
    - `prompts/production/`: third-party, see `SOURCES.md`.
  - Add `prompts/production/LICENSE-APACHE-2.0` and copy the upstream copyright lines ("Copyright … OpenAI", "Copyright … Google LLC") and the SDK's MIT notice into `SOURCES.md` or file headers.
  - In `SOURCES.md`, say of the Anthropic API prompt that it is "quoted for research; not covered by this repository's licence".
  - In `CITATION.cff`, use `license: [MIT, CC-BY-4.0]`, which CFF 1.2.0 allows.

### S6. Code is not archived and the paper links a moving branch

- **Where:** `paper/sections/introduction.tex:126-128` (footnote), `README.md:50`, `docs/DATA_RELEASE.md:10`.
- **Evidence:**
  - The footnote and README point to the repository root, with no tag, commit or code DOI.
  - GitHub "Releases" currently hold only the `step-N-approved` tags.
  - The step-2 release is titled "Step 1 approved: related work.", a mislabel.
  - Journals and artifact reviewers expect the exact code version behind the numbers.
- **Fix:**
  - After merging, tag `v1.0` (the commit that produced the paper).
  - Archive it through the Zenodo–GitHub integration (software DOI), and cite tag and DOI in the footnote and README (`git clone --branch v1.0 …`).
  - Fix the step-2 release title.

### S7. The open terms question on Meta Muse Ember covers half of the published archive

- **Where:** `docs/DATA_RELEASE.md:109`, `docs/step10_release.md:30-31`, `PROJECT_LOG.md:1091`.
- **Evidence:**
  - The judge labels are about 8,100 of the archive's 16,189 files: `experiment/judge` 7,276, `pilot/judge` 576, `judge_validation/judge` 260, plus the validation labels.
  - They were published while Meta's model terms were marked "could not be read … to check by hand".
  - The wording is honest, but the check is still a precondition of redistribution.
- **Fix:**
  - Do the check before posting. Quote the governing clause and its URL in the data card in v2.
  - If the terms restrict redistribution, decide whether to withdraw or restrict the judge labels before the paper draws attention to the record.
  - Also add, in one line, that hosting providers' terms (Together, DeepInfra, Prime Intellect, Fireworks, Google Vertex) were not assessed. Only model licences were.

### S8. Paper text is inconsistent on what is released, and has no availability statement

- **Where:**
  - `paper/sections/conclusion.tex:23` ("We release our benchmark and code");
  - against `abstract.tex:16` ("benchmark, code and data") and `introduction.tex:126` ("all model outputs and labels");
  - no data/code availability section anywhere.
- **Evidence:**
  - pdftotext of `paper/main.pdf` p.14: "We release our benchmark and code to support this work."
  - Availability appears only as footnote 1, which gives no licences and no version.
- **Fix:**
  - Change the Conclusion to "benchmark, code and data".
  - Add an unnumbered "Data and Code Availability" paragraph (after Ethics) giving:
    - the repository with its tag or software DOI;
    - the data DOI (concept DOI);
    - the licences (MIT; CC BY 4.0, subject to provider terms);
    - what is *not* released (the raw response cache, 2.6 GB; development checks).
  - "All model outputs" in the Introduction overstates. The raw responses in `runs/cache` and the Step 4/6 development outputs are not released. Say "all model outputs and labels behind the reported results".

### S9. The data card's description of content and provenance is incomplete

- **Where:** `docs/DATA_RELEASE.md:23`, `:91-93`.
- **Evidence:**
  - `judge_validation/` also contains material the card does not describe:
    - `claude_extra_rater_*.json` (4 Claude agents);
    - `label_tool.html` (385 KB);
    - `label_key.json` (unblinding key);
    - `filler_audit/`;
    - `compactions/` and `reader/` (development runs, including `summary_single` for App. D (iv));
    - `power.*` and `scores.*`.
  - "All text … that is not a file name, an ID or a number was generated by AI models" is not true for the files our own scripts wrote (`*.md` reports, `label_tool.html`) or the `who` field (M1).
- **Fix:** In v2, list these items and change the sentence to "generated by AI models or by our scripts".

---

## Minor

1. **`\pdfoutput=1` missing (`paper/main.tex:1-5`).** The ACL template puts `\pdfoutput=1` in the first 5 lines so arXiv uses pdfLaTeX. The project dropped it. arXiv usually auto-detects from the PDF figures, but add it to be safe. It is one line.
2. **Draft-only content in the arXiv source.** arXiv publishes comments.
   - `paper/main.tex:24-26` define `\todo`/`\draftnote` with the comment "notes are shown in red and removed before submission". They are unused, so delete them.
   - `main.tex:15`, `% \usepackage{inconsolata} % not installed here; ACL template default`: either enable inconsolata (arXiv has it; the ACL style expects it) or delete the line.
   - Section header comments mention the internal workflow ("drafted in Step 1, revised after internal review", "written last, in Step 9"). They are harmless but can be removed.
   - Nothing sensitive was found in any `.tex`, `.bbl`, `.sty` or `.bst` file. All 28 files are identical to `paper/` and all are used.
3. **`scripts/make_arxiv.py`:**
   - The docstring at :3 says it "copies … into release/arxiv/", but it does not.
   - :25 and :60 claim a fixed archive. `tarfile.open(..., "w:gz")` writes the current time and the file name into the gzip header (header mtime = 2026-12-15 11:04:53 UTC), so the `.tar.gz` SHA-256 changes on every build. Use `gzip.GzipFile(mtime=STAMP, filename="")` around an uncompressed tar.
   - :66 runs only 2 passes. In a clean folder the log still says "Label(s) may have changed. Rerun", which the check at :72 does not catch. Run 3 passes, or check for `Rerun to get`.
4. **PDF metadata.** `pdfinfo paper/main.pdf` shows empty Title and Author. Add `\hypersetup{pdftitle={…}, pdfauthor={…}}` after the `acl` package.
5. **Footnote URLs break mid-string in text extraction** ("zenodo.2 5233727", "Ars lanJajja1"). The links themselves are correct. Optionally put the URLs on their own lines or use the shorter concept DOI.
6. **`CITATION.cff:25-34`.** `preferred-citation` (type article) has no `url`, `doi` or `journal` until the arXiv ID exists, so GitHub's "Cite this repository" BibTeX will have no locator. Add `url: https://github.com/...` and the Zenodo identifier now.
7. **`PROJECT_LOG.md:1078-1079`** still says "the DOI still a placeholder". It is filled in.
8. **`README.md:40`** says `docs/` holds "the review of each project step". Reviews exist only for steps 1–5 and 9.
9. **`README.md:84-86`.** Say how to rerun after an alias moves (`--allow-new-version` exists on `run_compaction.py` and `run_reader.py`). Otherwise outsiders hit a hard stop.
10. **`data/error_analysis/supersession_errors_sample.json` `method`.** It says "item 54", but the changed item has `i: 53` (0-based). Also, the paper (`analysis.tex:8-10`) says "the authors agreed with 59", while the file says "the researcher". Align the two.
11. **`paper/sections/analysis.tex:10`.** "released with the data" should point to the actual location, `data/error_analysis/` in the repository. The Zenodo `error_sample.json` has no categories.
12. **`scripts/package_release.py:43-45`.** The safety scan checks only keys and paths. Add personal names (see M1) and `gen-` IDs. Also scan the *output* of `content()` for every JSON key named `who`, `labeler`, `user` or `email`.
13. **Zenodo affiliation** reads "University of Central Punjab". The paper says "FOIT, University of Central Punjab, Lahore, Pakistan". Make them the same.
14. **`docs/DATA_RELEASE.md:48`.** The filler "Version" cell is blank. Write "not pinned (alias only)".
15. **`docs/DATA_RELEASE.md:111`.** "Tencent Hy4 flash" should be "Tencent Hy4 Flash". Cite the licence URL. Its no-output-restriction claim is consistent with `huggingface.co/tencent/Hy4-base/blob/main/LICENSE` (Tencent Hy License 1.0: Apache-derived; no Output clause, no territory clause, only MaaS terms in §10). Note that Tencent's *other* licences, for example Hy-MT2 and Hunyuan Community, *do* bar using outputs to improve other models, so the exact licence matters.
16. **Git history leaks the local path in more files than documented.**
    - `docs/step10_release.md:51-54` and `PROJECT_LOG.md` say that only earlier *PDFs* contain the local Windows path.
    - Scanning every blob in history (`git rev-list --all --objects | git cat-file …`) finds `C:\Users\<windows user>` in:
      - 18 old versions of `PROJECT_LOG.md`;
      - 3 old versions of `docs/RUNNING_ON_WINDOWS.md`;
      - 13 old `paper/main.pdf` blobs.
    - The current versions are clean.
    - The harm is the same (a Windows user name). Correct the note so it is accurate, or rewrite history if the user name matters.
    - **No API key in history:** the 5 `OPENROUTER_API_KEY=` hits are placeholders (`.env.example`, `docs/RUNNING_ON_WINDOWS.md`, value length 9–19), not keys.

---

## Checked and fine

- **Zip integrity:**
  - `release/stale-after-summary-runs-v1.zip` SHA-256 `579f18bf…6af6` matches the docs.
  - Its MD5 `c476b4f7…` matches Zenodo's published file.
  - It has 16,189 entries.
  - `MANIFEST.sha256` covers all 16,188 other files, with 0 mismatches, 0 missing and 0 extra.
- **Zip privacy scan** (my own patterns, wider than the script's):
  - 0 OpenRouter, Anthropic or OpenAI keys, and 0 bearer tokens;
  - 0 Windows paths;
  - 0 e-mail addresses;
  - 0 `gen-…` IDs, and no `generation_id` key;
  - `batch_id` is always null;
  - the 40 "/home/" hits are summary text ("work/home/family").
  - The only personal-name hits are M1 and the author line in README.md.
- **Data card numbers checked against `results.json` and `spend.jsonl`:**
  - total $63.0656 → US$63.07;
  - calls dated 2026-12-10 to 12-14;
  - 284/288 filtered plus 9 others;
  - 37 empty (32+3+2);
  - 24 wrong-set labels (15+9);
  - folder layout and model and prompt folder names;
  - model IDs and dated versions match `configs/experiment.yaml` and `configs/judge.yaml`.
- **README numbers:**
  - 8.8 pp (86.3 vs 95.1);
  - about 5 pp per round (86.3/80.9/75.3);
  - Codex CLI 67.6% → "68%";
  - stale passed on 82.7% → "83%";
  - ledger +8.5 pp and 90.3/90.3/88.7.
  - All match the paper and `results.json`.
- **Fresh-clone reproduction** (Python 3.14.5, clean venv from `requirements.txt`, released `experiment/` folder):
  - `build_analysis_data.py` (about 3 min) gives byte-identical CSVs;
  - `analyze_results.py` gives a byte-identical `results.json` (`22d9affd…`) and `results.md`;
  - all 8 tables are identical with `git diff --ignore-cr-at-eol`;
  - the figures differ only in `/CreationDate`;
  - 144 tests pass.
  - The README's statement that it was checked this way is true.
- **arXiv package:**
  - 28 files, identical to `paper/`, nothing extra;
  - compiles from an empty folder with MiKTeX pdfTeX: 23 pages, no errors, no undefined references;
  - the output PDF has the same size as `paper/main.pdf` (468,291 bytes);
  - no `PTEX` or local path in the built PDF;
  - no secrets or personal data in comments.
- **`paper/main.pdf`:**
  - it is in sync with the `step-10` sources: a clean build of the arXiv package differs from it only in `/CreationDate`, `/ModDate` and `/ID`;
  - 0 hits for local paths (PDFs in earlier commits still contain `C:/Users/<user>/…`, as documented);
  - all 34 link targets are well-formed;
  - the GitHub and DOI links resolve (HTTP 200; DOI 302 → Zenodo).
- **Abstract:** 200 words, and its numbers agree with Results and the README.
- **`PREREGISTRATION.md`:**
  - unchanged on `step-10` (SHA-256 `edac1891…` = the Step 9 record);
  - it makes **no** promise about releasing data or code, so the release creates no undocumented gap and needs no new Deviation entry;
  - the AI reference labels are already covered by deviation 19;
  - the `step-1-approved` tag cited in Appendix A exists on GitHub.
- **Repository hygiene:**
  - `.env` was never committed (`git log --all -- .env` is empty), and no blob in the whole history contains an OpenRouter or Anthropic key (all blobs scanned; only placeholders);
  - `.env`, `runs/` and `release/` are ignored;
  - no tracked file holds a key, a personal path or an e-mail other than the paper's contact address;
  - no blob over 1 MB in history (pack 20 MB).
- **`CITATION.cff`:** valid (`cffconvert --validate`: "valid according to schema version 1.2.0").
- **AI-assistant disclosure** (Ethics, README): names the tool and model and lists code, analyses, reference labels A, error categories and drafting. Responsibility is stated. This is adequate. The Ethics cost scope matches `spend.jsonl`.
- **Provider-terms notice:** honestly worded ("not legal advice", "may remain subject", "users are responsible"). It correctly says CC BY 4.0 cannot add restrictions, so "please do not train" is a request.

---

## Response (2026-12-15)

Every finding was rechecked before it was acted on. All were confirmed. Fixed in the repository
and in the v2 archive unless marked otherwise.

| Finding | Response |
| --- | --- |
| M1 name in reference A labels | Confirmed: `"who": "Arslan Haroom"` in all 208 labels. Fixed: `package_release.py` replaces every `who` field; the scan now stops on authors' names (outside the data card) and on OpenRouter generation IDs. New archive v2. The paper cites Zenodo's all-versions DOI `10.5281/zenodo.25233726`, so it resolves to v2. |
| M2 Zenodo creators | Confirmed. **Researcher:** add Anam Mustaqeem (and the full affiliation, related works) when publishing v2. |
| M3 `main` lacks the release | Confirmed. Merge at approval, **before** posting to arXiv. |
| S1 venv not activated | Fixed in README and data card: activate, `mkdir -p runs`, move the archive into `runs/`, and a check (`git diff --ignore-cr-at-eol paper/tables`, `results.json` SHA-256). |
| S2 versions | Fixed: `requirements-lock.txt` (pip freeze of the paper's environment); Python 3.14.5, R 4.6.2, lme4 2.1.0 and MiKTeX stated in README and data card; R refit time stated. |
| S3 not every number recomputable | Fixed: v2 adds `step6_length/` (Appendix B item 9) and `checks/`; every folder now has its `runs/` name (`pilot/` became `step6_pilot/`); commands for Tables 10 and 11 and the power analysis documented and verified byte-identical in a fresh clone. Claim narrowed to "every table and figure". |
| S4 one fixed provider | Confirmed (filler: Fireworks 7,190, DeepInfra 426, Tencent 52, Pearl Research 10; from 11 December every model had one provider). Fixed in Appendix D and the data card; "model version" changed to "model ID served". |
| S5 licensing | Partly as suggested: `LICENSE` stays a plain MIT text so that GitHub detects it; README states that it covers the code only. Added `prompts/production/LICENSES/` (Apache-2.0 text, Codex CLI NOTICE, Anthropic SDK MIT notice, fetched from the pinned upstream versions), a "Licences and notices" section with copyright lines and changes in `SOURCES.md`, and `license: [MIT, CC-BY-4.0]` in `CITATION.cff`. Ethics names each prompt's licence. `data/LICENSE.md` states CC BY 4.0 for the benchmark folder. |
| S6 code version | Paper, README and data card cite release `v1.0`. **Researcher:** create the GitHub release `v1.0` on the approval commit; optionally turn on Zenodo's GitHub integration first for a software DOI. The step-2 release title was corrected on GitHub ("Step 2 approved: related work."). |
| S7 Meta terms | A new web search found no licence or output terms for Muse Ember (a gateway listing only refers to Meta's general Terms). **Researcher:** check before posting. Data card now says hosting providers' terms were not assessed. |
| S8 release wording | Fixed: Conclusion "benchmark, code and data"; Introduction "the model outputs and labels behind our results"; new "Availability" paragraph in the Ethics Statement (repository and release, DOI, licences, what is not released). |
| S9 data card contents | Fixed: every part of `judge_validation/` listed; "generated by AI models" now excludes what our scripts wrote. |
| Minor 1–4 | Fixed: `\pdfoutput=1`; draft macros and workflow comments removed; inconsolata enabled (the ACL default); `make_arxiv.py` docstring, deterministic gzip (same SHA-256 on two builds), three passes with a rerun check; PDF title and author set. |
| Minor 5 URL breaks | Fixed: in the footnote and the Availability paragraph each link has its own line and can break only at a slash. |
| Minor 6 CITATION locator | Fixed: `url` added to `preferred-citation`; Zenodo all-versions DOI under `identifiers`. |
| Minor 7, 8, 9 | Fixed: log text, README `docs/` description, `--allow-new-version` documented. |
| Minor 10, 11 | Fixed: the error sample's note says "item 54 of 60, i = 53"; the paper (Section 7 and Limitations) says the first author checked the sample and points to `data/error_analysis/`. |
| Minor 12 | Fixed with M1. |
| Minor 13 | **Researcher:** use "FOIT, University of Central Punjab, Lahore, Pakistan" on Zenodo. |
| Minor 14, 15 | Fixed: filler version "not pinned (alias only)"; "Hy4 Flash". Licence link added from the model's own page (`huggingface.co/tencent/Hy4-Flash`, Tencent Hy License 1.0); its Section 10 binds only large model-as-a-service businesses, so the no-output-conditions claim stands. |
| Minor 16 history | Confirmed: 18 old versions of `PROJECT_LOG.md`, 3 of `docs/RUNNING_ON_WINDOWS.md` and 13 of `paper/main.pdf` hold the path; no current file does. Notes corrected; history not rewritten. |
