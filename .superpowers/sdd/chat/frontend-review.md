# Task 1 frontend — scoped review

日期：2026-11-27。

## Verdict

- **Specification: PASS for the frontend implementation handoff.** No Critical, Important, or Minor defects found against the task brief and approved static design constraints. The root task can proceed with backend dispatch and real integration.
- **Engineering quality: PASS for the reviewed scope.** Protocol parsing, request ownership, safe rendering, and prompt-history construction are consistent and reasonably small for a native single-page interface.
- **End-to-end acceptance: pending.** No real Gin/model request, rendered desktop/mobile comparison, IME session, or browser clipboard interaction was executed in this review. Source/design consistency is not a claim of completed browser or live-model acceptance.

Reviewed the complete new files supplied in `frontend-review-package.txt` and current `web/index.html`, `web/styles.css`, `web/app.js`, `web/app.test.mjs`, against `task-1-brief.md`, `task-1-report.md`, `.superdesign/design-system.md`, and `docs/chat-ui-design.md`. No source files were modified.

## Findings

No actionable implementation defects found.

## Requirement evidence

| Requirement / risk | Evidence and assessment |
|---|---|
| Actual API, no mock chat | Model list uses GET `/v1/models`; chat sends POST `/v1/chat/completions`. Startup contains no sample history or fabricated assistant answer. Request fields match the approved subset and defaults. |
| SSE network and UTF-8 boundaries | `readChatStream` uses a fatal streaming TextDecoder, retains partial lines and trailing CR, handles CRLF/LF/CR, joins multiple data lines, ignores comments/other fields, and parses only complete blank-line-delimited events. Byte-by-byte multilingual/multiline/usage regression passed freshly. |
| Completion/error lifecycle | Completion requires an accepted `finish_reason` and a complete `[DONE]` event. DONE alone, finish alone, unfinished DONE, malformed frames, in-stream error and premature EOF fail. choices=[] updates usage without indexing an absent choice. Reader cancellation/release runs in finally. |
| Cancellation and stale writes | One active job owns conversationId, assistantId and AbortController. Stop clears active ownership before aborting. Switch/new/current deletion and connection changes stop generation. Delta, usage, success, catch and finally all check ownership; an old request cannot complete or mutate a newly selected job. This was source-reviewed; DOM-level stale-event tests remain an integration opportunity. |
| Retry and valid history | `buildMessages` includes only earlier turns whose latest attempt is nonempty and completed, then the selected user question. Stopped/error/generating attempts and empty assistant output are excluded, preserving alternation. Retrying an earlier turn branches; retrying the latest appends an attempt. Fresh retry-history regression passed. |
| Safe rendering and key storage | Message, error, model/history labels use DOM text APIs. No model HTML insertion or eval exists. Persisted object contains version, activeId and conversations; connection/key are separate page-local variables. The optional key is used in Authorization and cleared from the password field when settings close. |
| Model and connection state | Existing conversations keep their model fixed. Only a successful real model-list response enables sending; unavailable aliases remain visibly unavailable. Connection checks use a distinct abort controller and ignore superseded results. |
| Input and scrolling | Composition state, `event.isComposing` and legacy keyCode 229 guard Enter submission; Shift+Enter remains a newline. Textarea grows to 160px. Streaming follows only while the user remains near the bottom; otherwise it preserves position and exposes the bottom control. Browser behavior remains to be exercised. |
| Approved layout | CSS uses #202123 sidebar, #343541 text/hover, white canvas, #F7F7F8 assistant rows, #E5E7EB borders, #10A37F accent, 15px/1.8 font, 260px sidebar, 760px message width and 800px composer. Narrow layout uses a drawer, inert main/sidebar regions and explicit focus handling. No gradients, hero, background imagery or mock cards were introduced. Rendered visual matching is pending. |

## Fresh verification

Only syntax and three affected protocol/history tests were rerun; no broad suite was repeated:

```powershell
node --check web/app.js
node --test --test-name-pattern='handles every byte boundary|requires both a normal finish|builds retry context' web/app.test.mjs
```

Both commands exited 0. Three selected tests passed. The implementation report separately records eight passing Node tests; that broader result was read, not independently repeated here.

## Integration work still required

- Real Gin SSE content before generation finishes, with ordinary/multiturn prompts and fixed per-conversation model selection.
- Stop/switch/new/delete while a real request is active; verify both stale DOM protection and Go-side cancellation/slot release.
- Desktop/mobile rendered comparison, drawer keyboard interaction, Chinese IME, long-answer scrolling, copy, retry branches, reload restoration and absent persisted credentials.
- Verify server errors and context overflow display in the appropriate assistant row without falsely marking completion.

These are the already-planned integration acceptance items, not reasons to block backend implementation or claims of frontend defects.
