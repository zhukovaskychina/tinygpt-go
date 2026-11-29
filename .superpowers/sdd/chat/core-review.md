# Shared generation core — scoped review

日期：2026-11-27。

## Verdict

- **Specification: PASS for the reviewed core.** No Critical, Important, or Minor implementation findings. The ASCII review's malformed-surrogate finding is resolved.
- **Engineering quality: PASS for the reviewed scope.** The shared loop preserves CLI entry behavior and gives HTTP a synchronous incremental path with private KV/RNG/text state. This verdict does not cover HTTP handlers, SSE framing, frontend integration, shutdown, server concurrency limits, or model reasoning/MCP capability.

Contract: `.superpowers/sdd/chat/progress.md` generation interface and `docs/openai-gin-server-plan.md` sections 8–10. Source baseline was the complete owning files supplied in `core-review-package.txt`, checked against current source because the project has no Git repository.

## Findings and resolved feedback

No new actionable implementation defects found.

The earlier ASCII Minor is closed: `LoadCheckpoint` now calls `validateJSON` before the potentially lossy standard unmarshal. The raw string scan rejects unpaired high/low surrogates, consumes valid pairs correctly, and skips escaped backslashes/quotes. The JSON token pass rejects duplicate decoded keys within each object and trailing additional values. Literal U+FFFD, valid surrogate pairs, and the literal escaped text `\\ud800` remain accepted. The focused regression test passed.

## Requirement evidence

| Requirement | Reviewed behavior and evidence |
|---|---|
| Cancellation before and during prefix/each generated step | `GenerateStream` checks entry cancellation. `decodeRun` checks before every generation iteration, before each cached prefix token, and after model evaluation before selection. HTTP always uses incremental KV evaluation, including scalar-config models. Tests cover already-cancelled entry and cancellation from the first content callback. Mid-prefix checks were source-reviewed, not separately timed in this review. |
| True synchronous incremental callbacks | Selected text tokens call `onToken` inside the decoding loop before the next step. `textStream` calls `emit` synchronously when complete non-stop text becomes visible. Callback errors propagate out; no producer goroutine or unbounded channel is introduced. Cancellation-after-first-content and text callback failure tests passed. |
| CLI compatibility | CLI wrappers still use `context.Background`, no callback, existing temperature validation/greedy choice, rolling window behavior, and the existing tokenizer-aware filter. HTTP budget validation prevents rolling truncation. Adding Sampled accounting does not change RNG calls, logits, Generated counting, or CLI stop behavior. Deterministic CLI/core comparison and legacy-logit migration regression passed. |
| Token usage including hidden stopping tokens | Both selection branches increment `status.Sampled` before checking EOS/profile stop. String-stop matching happens after selection, so the completing stop token is counted too. PromptTokens is the full supplied prefix length, including BOS/template. CompletionTokens comes from Sampled, not visible output or re-tokenization. |
| UTF-8 and byte fallback | Shared UTF-8 constraints prevent invalid byte choices and reserve budget for complete characters. `textStream` buffers incomplete sequences, emits only complete valid UTF-8, and explicitly errors on invalid/incomplete sequences. Chinese byte-boundary and incomplete-tail tests passed. |
| String stops across tokens | Possible stop prefixes remain withheld; the earliest complete match in pending text excludes the stop and terminates decoding. A pending prefix that never completes is flushed at normal EOF. Unicode stop suppression and pending-prefix flush tests passed. |
| Exact HTTP text and history | `BuildChatPrefix` validates alternating user/assistant roles ending in user and retains message content/history verbatim. It rejects invalid UTF-8/blank content without trimming accepted content. Core validates the full input+completion budget, does not append a persona itself, and does not TrimSpace emitted content. The prefix/history exact-text test passed. |
| Request isolation | Each request constructs its own decoder state, RNG, UTF-8 filter, stop buffer and status. Prefix is copied before appending generated tokens. Model weights must remain immutable, as the interface contract explicitly requires. |

## Fresh verification

Only affected tests were executed; no broad suite was repeated:

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test -count=1 -run '^(TestStrictJSONPreservesUnicodeAndRejectsLoss|TestStreamTextByteBoundariesAndStops|TestStreamTextFlushAndFailure|TestGenerateStreamMatchesDecodeAndCancels|TestBuildChatPrefixDoesNotDropHistory|TestProtocolMigrationPreservesIDsAndOldLogits|TestDecoderReportsRealStopOrLimit)$' -v .
```

Exit 0; all seven selected tests passed. No source/tests, checkpoints, datasets, frontend files, or server files were changed during this review. Only this review report was written.

## Nonblocking coverage opportunities

- Add a deterministic cancellation test that cancels during prefix processing, rather than before entry or after first content.
- Force EOS/profile/string stops through `GenerateStream` and assert exact CompletionTokens, including byte-fallback stop strings and hidden stopping tokens.
- Compare nonzero-temperature output with the CLI core using a fixed seed; add overlapping/multiple string stops and whitespace-preservation cases. Current parity test exercises greedy fused inference.

The code paths for these cases were reviewed; these are coverage suggestions, not claims of observed defects or requirements for extra broad testing.
