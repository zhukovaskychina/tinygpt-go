# Backend fix 1 — scoped re-review

日期：2026-11-27。

## Revised verdict

- **Specification: PASS for the previously reviewed backend scope.** The Important non-streaming write-bound finding in `backend-review.md` is resolved.
- **Engineering quality: PASS.** No new Critical, Important, or Minor defects found in this fix or its affected ordinary/SSE response paths.

This review covers `server_writer.go`, the ordinary completion write in `server_http.go`, the shared SSE writer integration, CLI timeout wording, and the associated regression test. It does not expand the audit to unrelated application features or model quality.

## Why the original finding is closed

`serverResponseWriter.write` applies a transport write deadline before any payload write, checks short writes, explicitly flushes while the deadline is active, and clears it only after successful transport progress. The explicit flush matters: clearing a deadline after merely buffering a small response would not bound the eventual socket write.

The ordinary completion path now marshals the same structured response, sets the JSON content type/length, and writes it through this shared helper. A failed write records `response_write_failed`. If the original response has started, it does not attempt another JSON body; if it has not started, it clears the stale Content-Length before sending a regular error. Returning from the handler runs the existing slot-release defer.

SSE uses the same helper per frame. No overall short Server.WriteTimeout was introduced, so time spent computing between frames remains governed by the generation context rather than an accidentally expired connection write deadline. Gin retains status/body accounting; ResponseController reaches the underlying error-aware writer. The ErrNotSupported allowance permits in-memory recorders; the production net/http writer supports deadlines.

JSON marshaling and output collection still preserve response whitespace, newline and quotes. Usage, normal completion structure, SSE finish/usage/DONE sequence and the generator itself are unchanged by this fix.

## Regression evidence

The implementation report records the new real-TCP test failing before the fix after 2.02s with the generation slot retained, then passing after the fix. The test deliberately fills an unread connection's buffers, waits for the handler to finish, checks `response_write_failed` and a released slot, and verifies that the next ordinary request succeeds with exact text. The controlled large response is transport-test instrumentation, not model output or a model-quality claim.

Fresh checks executed in this review:

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test -count=1 -run '^TestServerWriteDeadlineReleasesUnread(Completion|Stream)$' -v .
```

Exit 0. Unread SSE passed in 0.18s; unread ordinary completion passed in 0.16s. Package output: `ok tinygpt 0.834s`.

The report additionally records ten repetitions of both write regressions, all TestServer checks and vet passing. Root independently reported real-checkpoint JSON/SSE parity after the fix. These broader checks were not repeated here.

No code, tests, checkpoints, training data or dependencies were changed in this re-review. Only this report was written. Earlier race-detector/environment limitations and known model-language errors remain unchanged; they do not invalidate closure of this specific transport defect.
