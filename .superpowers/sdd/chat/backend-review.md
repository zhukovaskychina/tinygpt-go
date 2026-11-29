# Task 3 Gin backend — scoped review

日期：2026-11-27。

## Verdict

- **Specification: PARTIAL.** The supported HTTP/SSE protocol, model dispatch, validation, request isolation and generation behavior conform to the reviewed contract. One Important write-bound issue remains on the non-streaming path.
- **Engineering quality: PARTIAL pending the finding below.** No Critical or additional Important/Minor defects found. Fix the bounded normal-response write before marking the backend review passed.

Reviewed the complete files in `backend-review-package.txt` against `task-3-brief.md`, `task-3-report.md`, and `docs/openai-gin-server-plan.md`. No production source, tests, dependencies, model files or datasets were modified. No broad suite was rerun.

## Important — non-streaming response writes can retain the global slot indefinitely

**Location:** `server_http.go:289`, together with slot release at `server_http.go:208`; HTTP server setup in `server_cli.go` does not configure a WriteTimeout. **Confidence:** high for the code-path defect; this review did not execute the unread non-streaming reproduction.

SSE frames explicitly use `ResponseController.SetWriteDeadline`, while the successful `stream=false` path calls `c.JSON` without any write deadline. The generation context's timeout does not interrupt a blocked network Write. The handler releases its generation slot only when it returns, so a client that keeps a connection open without reading responses can fill transport buffers and then leave the handler blocked in the final JSON write. Repeated valid pipelined requests can reach this condition even though individual model outputs are bounded. At the default concurrency of one, other generation requests then remain busy until the peer disconnects or the server is forcibly closed.

This leaves the request lifetime/backpressure guarantee incomplete. The existing unread-SSE test establishes the bounded streaming path; it does not cover ordinary completion writes.

**Smallest fix:** bound the final non-streaming JSON write using the existing ResponseController/write-timeout mechanism, clear the deadline when safe, and detect/log write errors without attempting a second response after headers/body have started. Avoid introducing an overall short Server.WriteTimeout that would undo the per-frame SSE behavior. Releasing the generation slot earlier alone would not bound the blocked HTTP handler, so it is not a complete remedy.

**Covering test:** use real TCP and an unread response (with a controlled sufficiently large response or enough pipelined valid responses to fill buffers), assert the normal write exits within its deadline, the slot is released, and a subsequent ordinary request succeeds. Keep the existing SSE deadline and generation cancellation tests passing.

## Reviewed behaviors without findings

| Requirement / risk | Assessment and evidence |
|---|---|
| Strict HTTP request validation | The shared strict JSON pass rejects invalid UTF-8, surrogate loss, duplicate decoded keys and trailing values. Exact field allowlists reject case aliases/unsupported fields; object/type/null validation covers top-level fields, messages and stream options. Token aliases, positive bounds, seeds, roles, final-user alternation, body/message bounds and unsupported OpenAI parameters are checked. Fresh strict-request tests passed. |
| Model loading and immutability | CLI loads one configured checkpoint/tokenizer/persona before listening, verifies usable template/newline/context, and publishes only the configured alias. Client model values are map lookups, not file paths. Generation defaults to the actual shared model core. Server inference does not mutate weights; request KV/RNG/text state is private. |
| Normal versus streamed generation | Both call the same generator with the same prepared prefix/options. Non-streaming accumulates callback text with no TrimSpace; streaming writes each callback synchronously. Root's SDK smoke artifact records equal real-checkpoint output and usage. |
| True SSE and finish sequence | Role, content, finish, optional choices=[] usage, and one DONE are emitted in order with stable metadata. Early chunks carry usage:null when requested. Each frame is JSON-encoded, written synchronously, deadline-bounded and flushed through an error-aware unwrapped writer. There is no producer channel or post-completion typing simulation. |
| Cancellation, busy behavior and isolation | A capacity channel gives immediate 429 before SSE. Request timeout and server shutdown cancel the generation context; handlers invoke generation synchronously. Callback write failure cancels and returns. Disconnected requests do not receive an attempted normal finish. Fresh real-TCP first-content/disconnect/slot-release test passed. |
| Midstream failures and usage | After SSE starts, errors use a public error frame and omit normal finish/DONE. Private generator errors are not serialized. Prompt/completion counts come from GenerationResult, including hidden sampled stopping tokens. Fresh error-only termination and exact-context tests passed. |
| Shutdown | Signal context cancels active generation; Shutdown drains with a five-second bound and Close handles failure. No uncancelled generator goroutine is spawned by the handler. The implementation report records separate shutdown/request-deadline tests. |
| Static paths, auth and logging | Only three embedded assets are served; no workspace filesystem handler or wildcard CORS is installed. Missing /v1 routes return structured JSON404. Optional Bearer auth checks a fixed key using constant-time digest comparison. Logs use metadata/codes, not raw messages, keys or private generator failure text. Fresh routes/auth/readiness tests passed. |

## Fresh verification

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test -count=1 -run '^(TestServerStrictRequests|TestServerContextBudgetBoundary|TestServerRoutesAuthAndReadiness|TestServerStreamErrorOmitsNormalFinish|TestServerSSEFirstContentThenCancelReleasesSlot)$' -v .
```

Exit 0; all five selected tests, including strict-request subcases, passed. Full tests, vet, module verification and repeated concurrency/deadline tests were reported by the implementer and were not repeated in this review. The SDK environment cannot run the race detector without additional tool installation; none was attempted.

## Existing root integration evidence read

- `out/openai-sdk-smoke.json`: openai-python 3.60.0 against the actual local service; models, JSON/SSE equality, real usage, earlier first content, length/string stop, invalid requests and isolated stream-error handling passed. Recorded real output was `我叫乌拉尔的野兔。`, with 48 prompt and 10 completion tokens.
- `out/web-browser-smoke.json`: real Edge/checkpoint identity, copy, history reload, retry branch, stop/send-after-stop, switching cancellation, offline/reconnect, memory-only key behavior and 390×844 mobile drawer passed. Native IME was explicitly not tested.
- The recorded father-name repetition is model output quality, not evidence of protocol substitution or a backend regression. It remains accurately preserved in the smoke records.

These integration records do not cover the non-streaming unread-write finding and should not be used to dismiss it.
