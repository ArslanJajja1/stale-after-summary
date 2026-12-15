# Production compaction prompts: sources and how each tool uses them

Collected 2026-12-10. The `.md` files in this folder hold the exact prompt texts. Each tool's
license allows reuse with attribution, except where noted. These files are **not** covered by the
repository's MIT licence; see "Licences and notices" below.

| File | Tool | Source (exact version) | License |
| --- | --- | --- | --- |
| `codex_cli_compact_prompt.md`, `codex_cli_summary_prefix.md` | OpenAI Codex CLI | github.com/openai/codex, commit `fa16aac8053cba61278a31911cd0ea63971f950a` (2026-12-10), `codex-rs/prompts/templates/compact/prompt.md` and `summary_prefix.md` | Apache-2.0 |
| `gemini_cli_compression_system.md`, `gemini_cli_user_messages.md` | Google Gemini CLI | github.com/google-gemini/gemini-cli, commit `35ffa2f5c33482848418bda71b8e3585b93d2d6b` (2026-12-09), `packages/core/src/prompts/snippets.ts` (`getCompressionPrompt`, modern models, no approved plan) and `packages/core/src/context/chatCompressionService.ts` | Apache-2.0 |
| `anthropic_api_default.md` | Anthropic Claude API, server-side compaction (`compact_20260112`, beta) | platform.claude.com/docs/en/build-with-claude/compaction-threshold, read 2026-12-10. The page gives this text as "one of the default prompts"; the default varies by model | Quoted from Anthropic's documentation for research |
| `anthropic_sdk_default.md` | Anthropic TypeScript SDK, client-side compaction (`CompactionControl`, now deprecated) | npm `@anthropic-ai/sdk@0.115.0`, `src/lib/tools/CompactionControl.ts` (`DEFAULT_SUMMARY_PROMPT`) | MIT |

## Licences and notices

- **Codex CLI** (`codex_cli_*.md`): Copyright 2025 OpenAI. Licensed under the Apache License,
  Version 2.0 (`LICENSES/Apache-2.0.txt`); the project's NOTICE file is in
  `LICENSES/NOTICE-openai-codex.txt`.
- **Gemini CLI** (`gemini_cli_*.md`): Copyright 2025 and 2026 Google LLC (the headers of
  `chatCompressionService.ts` and `snippets.ts`). Licensed under the Apache License, Version 2.0
  (`LICENSES/Apache-2.0.txt`).
- **Anthropic TypeScript SDK** (`anthropic_sdk_default.md`): Copyright 2023 Anthropic, PBC.
  MIT licence; the full notice is in `LICENSES/MIT-anthropic-sdk-typescript.txt`.
- **Anthropic API** (`anthropic_api_default.md`): quoted from Anthropic's public documentation for
  research, with attribution. No licence is granted for it here.

Changes: from each Apache-2.0 and MIT source we kept only the prompt text as the tool sends it
(for Gemini CLI, the variant named in the table above), without the surrounding code. The prompt
texts are reproduced exactly; `gemini_cli_user_messages.md` adds headings that say which message
is which.

## How each tool runs compaction (what we copy, and what we do not)

**Codex CLI.** With a non-OpenAI provider, Codex appends the prompt as a final user message
after the full history ("local" compaction). The new history is: the most recent user messages,
kept word for word up to 20,000 tokens, plus the summary, prefixed by `summary_prefix.md`. With
OpenAI models, Codex instead calls OpenAI's server-side compaction, which returns an
**encrypted** item that cannot be read or scored. We therefore use the local path's prompt with
every model, including GPT models.

**Gemini CLI.** Compression starts at 50% of the model's context. The prompt is the system
instruction; the oldest 70% of the history is sent, followed by a user message (first or later
compression, see `gemini_cli_user_messages.md`). A second "verification" call asks the model to
critically evaluate and, if needed, improve the snapshot; its answer is the final summary. Any
`<scratchpad>` text is not removed. The newest 30% of the history is kept word for word, and the
summary is inserted as a user turn followed by a fixed model reply.

**Anthropic API.** Server-side compaction replaces everything before the compaction block with
the summary; nothing else is kept unless the developer adds it. The summary is readable text.

**Claude Code.** Claude Code is distributed as a compiled, proprietary program ("All rights
reserved"). Its compaction prompt is not published by Anthropic; copies on the web come from
deobfuscated or leaked builds. We do not extract or use it (see `docs/step4_design.md`).

## What our main design keeps from each tool

Main design (H1 to H7): the tool's **prompt and call procedure** (message layout, passes),
with **only the summary** carried into the next round and shown to the reader, as fixed in the
pre-registration (Section 6.3). What each tool additionally keeps word for word (Codex: recent
user messages; Gemini CLI: newest 30%) is studied separately in an exploratory condition.
