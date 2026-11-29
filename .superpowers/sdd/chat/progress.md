# SDD ledger — plan: docs/openai-gin-server-plan.md + docs/chat-ui-design.md

2026-11-27: Existing scaffold is not a Git repository. User authorized changes in this exact directory. Ruling: use a project-local ledger and explicit file ownership instead of Git worktree/commit scripts, which require a repository. Preserve existing checkpoints and training data.

| Task/interface | Scan result |
|---|---|
| 1 frontend | Approved design is authoritative; production page must contain no mock messages. Owns web/* only. |
| 2 generation | Existing CLI trims text and rolls context; HTTP needs exact budget and shared streaming core. Preserve CLI behavior. |
| 3 HTTP | Consumes GenerateStream and BuildChatPrefix below; owns server_*.go and dependency manifests. |
| 1↔3 | Same-origin /v1/models and POST /v1/chat/completions; SSE LF/CRLF and explicit completion contract. |
| 2↔3 | GenerateStream context cancellation, synchronous UTF-8 callback, sampled-token usage; immutable model weights. |
| 4 integration | Real TCP, pinned SDK, desktop/mobile browser, checkpoint preservation; reasoning target failures reported independently. |

Task 1 pending. Task 2 pending. Task 3 pending. Task 4 pending.

Interface: GenerationOptions{MaxTokens int, Temperature float64, Seed int64, Stop []string, StopTokenID int}; GenerationResult{FinishReason string, PromptTokens int, CompletionTokens int}; GenerateStream(context.Context,*GPT,*Tokenizer,[]int,GenerationOptions,func(string)error)(GenerationResult,error). BuildChatPrefix(*Tokenizer,Persona,[]Message)([]int,error) accepts complete alternating messages ending user, no history trimming. Caller validates input budget. Temperature 0=greedy. CompletionTokens counts all selections including EOS/profile/string stop.

Task 2 complete: shared decodeRun + GenerateStream + textStream + BuildChatPrefix. CLI and callback parity, cancellation, UTF-8 bytes, stop prefixes and JSON strictness tested; go test ./... passes. core-review.md spec and quality approved. ASCII review Minor (unpaired surrogate) fixed and re-reviewed. No checkpoint weights changed.

Task 1 complete: production assets implemented, 8/8 Node protocol tests and syntax pass; independent frontend-review.md approved spec/quality. Actual Gin/model/browser validation remains task4. Task3 dispatched chat_backend, owns server_*.go and dependency manifests. Root owns main wiring, docs and E2E.

Task3 fix round1 in progress: independent review Important normal-response write missing deadline. Backend reproduced on real TCP with occupied generation slot after2s; fixing shared bounded response writes. Root live SDK3.60.0 and Edge integration passed; actual father-name repetition preserved in docs/web-results.md. Root fresh full Go suite, 8 Node tests, build and CLI regression passed. New authorized docs/reasoning-expansion-plan.md read; implementation queued strictly after Web validation, beginning with size/information diagnostics and optimizer continuation support, no immediate ten-task mixed training.

Task3 fix round1/5 complete: normal and SSE writes share bounded/error-aware flush; original Important addressed and scoped re-review spec/quality PASS (backend-fix1-review.md). Root rebuilt canonical out/tinygpt.exe, restarted task-owned server PID6864, SDK final-smoke passed and Edge reloaded/connected. Task3 complete. Task4 evidence complete; broad final review pending. No parked implementation defects. Native IME manual session and -race unavailable are documented verification limits, not claimed passes.

Task4 complete: final broad review found one P2 caller stop spanning profileLF; single consolidated fix wave completed, exact sampled boundary finalized against held suffix, CLI unchanged, callback failures/cancel preserved. Full Go suite/vet/CLI and targeted actual HTTP/SDK passes; final-fix-review.md revised spec/quality PASS, no residual findings. Latest live canonical server PID85964 verified replaced binary, stopfix SDK report passed, Edge reloaded. Web/ASCII phase complete; user authorized reasoning-expansion phase now starts. Preserve this ledger: no Git history exists as replacement evidence. No old checkpoints overwritten.
