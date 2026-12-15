# Step 10: release notes (2026-12-15)

No API calls, no cost.

## Decisions

| Question | Choice | Who |
| --- | --- | --- |
| Code licence | MIT (`LICENSE`) | researcher |
| Where the run data go | Zenodo (DOI, versioned, 50 GB limit) | researcher |
| What goes there | Processed outputs: `runs/experiment`, `runs/judge_validation`, `runs/step6_pilot`, `runs/spend.jsonl`. Not `runs/cache` (2.6 GB of raw responses). | researcher |
| Data licence | CC BY 4.0, "to the extent the authors hold rights", plus a notice on provider terms | Claude |

The benchmark itself (`data/`) is already in the repository; its README now carries the licence
note too.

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

## What the release copy changes (the repository files are untouched)

`scripts/package_release.py` builds `release/stale-after-summary-runs-v1.zip` and, in the copy only:
- sets reference A's `labeler` field to "researcher, entering labels made with Claude Opus 5.5
  (reference A)", which removes a personal name;
- drops `generation_id` from every line of `spend.jsonl` (OpenRouter account identifiers);
- writes `MANIFEST.sha256` and uses fixed timestamps, so the same files always give the same zip.

The script refuses to build if any file contains an API key or a local user path.

## Checks

- **Secrets and paths:** no API keys and no local paths in the released folders. The only
  "Authorization" hit is a word in one of Qwen's garbled summaries.
- **Fresh-clone reproduction** (new clone, new virtual environment, Python 3.14, data unzipped
  into `runs/experiment`): the 3 analysis CSVs and `results.json` (`22d9affd…`) are byte-identical
  to the released ones; all 8 tables are identical apart from line endings; the 3 figure PDFs
  differ only in their creation dates; the PNGs are identical; 144 tests pass.
- **Paper PDF:** pdfTeX used to embed the full local path of `main.tex`; `\pdfsuppressptexinfo=-1`
  removes it (0 hits now). PDFs from earlier commits, which are public in the git history, still
  contain `C:/Users/<windows user>/Documents/Research/...`. This shows only a Windows user name and
  folder name; the history was not rewritten.
- **arXiv package:** `scripts/make_arxiv.py` packs only the files the paper uses (with `main.bbl`,
  checked to be newer than `refs.bib`) and test-compiles them in an empty folder: OK, 23 pages,
  no errors, no undefined references.

## Packages (in `release/`, not in git)

| File | Contents | SHA-256 |
| --- | --- | --- |
| `stale-after-summary-runs-v1.zip` | 16,189 files, 61.0 MB | `579f18bf3ef39e75b8868cbaecec5cef466cf877cc212ac59cd749466eb18af6` |
| `stale-after-summary-arxiv.tar.gz` | 28 files, 0.13 MB | `e9308e51338843dd3ee1c4f4ae93c79881a7b94b1f9ddd8b40e315befe85cd46` |

The arXiv package must be rebuilt once the Zenodo DOI replaces the placeholder.

## Placeholders still to fill

- `paper/main.tex`: `\zenodoDOI` is `10.5281/zenodo.XXXXXXX`.
- `README.md`: `ZENODO_DOI` (twice).
- `README.md` and `CITATION.cff`: the arXiv ID, once the paper is posted.
