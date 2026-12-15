# Step 10: release notes (2026-12-15)

No API calls, no cost. Senior review and responses: `docs/step10_review.md`.

## Decisions

| Question | Choice | Who |
| --- | --- | --- |
| Code licence | MIT (`LICENSE`, code only) | researcher |
| Where the run data go | Zenodo (DOI, versioned, 50 GB limit) | researcher |
| What goes there | Processed outputs: `runs/experiment`, `runs/judge_validation`, `runs/step6_pilot`, `runs/step6_length`, `runs/checks`, `runs/spend.jsonl`. Not `runs/cache` (2.6 GB of raw responses). | researcher (v1); `step6_length` and `checks` added in v2 after the review |
| Data licence | CC BY 4.0, "to the extent the authors hold rights", plus a notice on provider terms | Claude |
| Reference B (Grok) labels | Released | researcher |
| DOI cited in the paper | Zenodo's all-versions DOI `10.5281/zenodo.25233726` (v1 alone: `10.5281/zenodo.25233727`) | Claude, after the review |

The benchmark itself (`data/`) is in the repository; its README carries the licence note too.
The production prompts in `prompts/production/` keep their own licences; the licence texts and
upstream notices are in `prompts/production/LICENSES/`.

## Provider terms (checked 2026-12-15; a provider-level reading, not legal advice)

- Anthropic, OpenAI and Google (Gemini API): the customer owns the outputs (Google claims no
  ownership), but all three forbid using outputs to develop competing models. CC BY 4.0 cannot add
  restrictions, so the data card and README carry a notice ("may remain subject to the providers'
  terms… please do not train") instead.
- Open-weight models (DeepSeek V4.1 Flash MIT, Qwen4 35B-A3B Apache-2.0, GLM-5.3-Flash MIT, and
  the filler model under the Tencent Hy License v1.0): no conditions on outputs. Tencent Hy4 Flash
  has no territory exclusion.
- **xAI (Grok 4.7, reference B):** its terms (read through a secondary source; the site returned
  403) forbid letting third parties train on output. Claude first withheld reference B's labels;
  on 2026-12-15 the researcher decided to release all labels, so they are included, and the data
  card lists xAI's terms with the others.
- **Meta Muse Ember via Google Vertex (the judge):** the terms could not be read (HTTP 500, model
  card behind a login). **To check by hand.**
- Hosting providers' own terms (Together, DeepInfra, Prime Intellect, Fireworks, Google AI Studio,
  Google Vertex) were not assessed; the data card says so.

## What the release copy changes (the repository files are untouched)

`scripts/package_release.py` builds `release/stale-after-summary-runs-v2.zip`, with every folder
named as under `runs/`, and, in the copy only:
- sets reference A's `labeler` field and the `who` field of all 208 labels to "researcher,
  entering labels made with Claude Opus 5.5 (reference A)", which removes a personal name (v1
  missed the `who` fields);
- drops `generation_id` from every line of `spend.jsonl` (OpenRouter account identifiers);
- writes `MANIFEST.sha256` and uses fixed timestamps, so the same files always give the same zip.

The script refuses to build if any file contains an API key, a local user path, an OpenRouter
generation ID, or (outside the data card) an author's name.

## Checks

- **Secrets, paths and names:** none in the released folders (the script's scan, plus the
  reviewer's wider scan of v1). The only "Authorization" hit is a word in one of Qwen's garbled
  summaries.
- **Fresh-clone reproduction of v1** (new clone, new virtual environment, Python 3.14): the 3
  analysis CSVs and `results.json` (`22d9affd…`) are byte-identical to the released ones; all 8
  tables are identical apart from line endings; the 3 figure PDFs differ only in their creation
  dates; the PNGs are identical; 144 tests pass. The reviewer repeated this independently and
  also refitted the R models (default mode, R 4.6.2, lme4 2.1.0, 66 minutes):
  `hypothesis_tests.csv` and `main_model.csv` came out byte-identical.
- **Fresh-clone reproduction of v2** (archive moved into `runs/` as the README says):
  `results.json` again `22d9affd…`; `analyze_judge_validation.py` (Table 10),
  `score_results.py --out step6_pilot` (Table 11) and `power_analysis.py --out step6_pilot`
  (Appendix D) give files byte-identical to the released ones.
- **Paper PDF:** pdfTeX used to embed the full local path of `main.tex`; `\pdfsuppressptexinfo=-1`
  removes it (0 hits now). The git history is public and still holds the local Windows path
  (`C:/Users/<windows user>/...`) in 13 old versions of `paper/main.pdf`, 18 of `PROJECT_LOG.md`
  and 3 of `docs/RUNNING_ON_WINDOWS.md`. No current file has it. It shows only a
  Windows user name and folder name; the history was not rewritten.
- **arXiv package:** `scripts/make_arxiv.py` packs only the files the paper uses (with `main.bbl`,
  checked to be newer than `refs.bib`) and test-compiles them three times in an empty folder: OK,
  24 pages, no errors, no undefined references, no rerun warning. The archive is byte-identical on
  every build.

## Packages (in `release/`, not in git)

| File | Contents | SHA-256 |
| --- | --- | --- |
| `stale-after-summary-runs-v1.zip` (Zenodo v1, superseded) | 16,189 files, 61.0 MB | `579f18bf3ef39e75b8868cbaecec5cef466cf877cc212ac59cd749466eb18af6` |
| `stale-after-summary-runs-v2.zip` (for Zenodo v2) | 16,343 files, 61.6 MB | `dcf1808319cedee08ab41a8c640c165d007fe6bebc9b05af2f27787f8ab3e097` |
| `stale-after-summary-arxiv.tar.gz` | 28 files, 0.13 MB | `8d795f8eafec854b1f5a3e8eaaa38bb3bc408ee2243e8ec3f549c95eba635645` |

## Still to do

- Researcher: publish v2 as a new version of the Zenodo record, with both authors; check Meta's
  terms; create the GitHub release `v1.0` after the merge; post to arXiv.
- Claude: add the arXiv ID to `README.md` and `CITATION.cff` once the paper is posted.
