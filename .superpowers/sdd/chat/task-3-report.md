# Task 3 Gin HTTP service report

Implemented the Gin service and verified it with the actual `out/rabbit-ascii-4k.json` checkpoint. The parent task owns the CLI dispatch, Python SDK check, and browser acceptance.

- `server_cli.go` implements `serveCommand`, loads the checkpoint/tokenizer and the CLI persona once, requires a newline boundary token, and shuts down by cancelling generation before draining HTTP connections. It allows one configured chat model alias per process.
- `server_http.go` embeds the three page assets, serves the health and readiness probes, authenticates the two API routes when configured, and runs the shared generator synchronously with bounded concurrency. Logs include request ID, registered model alias, first-content latency, token counts, duration, finish reason, and error code.
- `server_types.go` validates the supported JSON request fields and structured errors. It rejects unsupported roles or fields, invalid UTF-8, malformed Unicode escapes, duplicate keys, over-budget history, and bodies above 1 MiB.
- `server_sse.go` writes and flushes each generator callback immediately, bounds each write, and sends an explicit error frame for failures after the stream has started. Normal streams end with the finish frame, optional usage frame, and one `[DONE]`.
- `server_http_test.go` adds nine backend tests, including real TCP streaming and real checkpoint output.
- `go.mod` and `go.sum` pin Gin v1.12.0. The module requires Go 1.25.0. Verification used `C:\Users\zx187\go\go1.27.2\bin\go.exe` on Windows amd64.

## Startup

Run from the TinyGPT project directory.

```powershell
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' run . serve
```

Default address `127.0.0.1:8080`, checkpoint `out/rabbit-ascii-4k.json`, alias `tinygpt-rabbit`, persona `data/persona/rabbit.json`, one concurrent generation, two-minute generation deadline, and a 15-second write deadline for each ordinary completion or SSE frame. Flags are `-addr`, `-model`, `-model-id`, `-persona`, `-concurrency`, `-request-timeout`, `-write-timeout`, and `-api-key`. The optional key also reads `TINYGPT_API_KEY`. The default request uses 128 output tokens, temperature 0.2, and seed 42. Setting temperature to 0 selects greedy decoding.

## Verification

- `go test -run '^TestServer' -count=1 -v .` passed. The real checkpoint answered `你是谁？` with `我叫乌拉尔的野兔。` in JSON and SSE. Both reported 48 prompt tokens and 10 completion tokens. The explicit stop sequence was withheld, and a one-token limit returned `length`.
- Real TCP tests received the first content before allowing the generator to finish, observed the busy response while the slot was occupied, and verified cancellation and slot release after disconnect or an unread response reaching its write deadline. Separate checks verified the application shutdown context, request deadline, and error-only SSE termination.
- Concurrent generation used the actual checkpoint with different chat histories and seeds. Both outputs and usage matched their sequential runs. One history included emoji, a newline, and ASCII.
- `go test -count=10 -run '^TestServer(SSEFirstContentThenCancelReleasesSlot|WriteDeadlineReleasesUnreadStream|ConcurrentGenerationIsolation|ShutdownAndRequestDeadlineInterruptGeneration)$' .` passed in 6.080s.
- `go test -count=1 ./...` passed. The root package took 6.294s.
- `go vet ./...`, `go mod verify`, and formatting checks passed. `go list -m` confirmed Gin v1.12.0 declares Go 1.25.0.
- The race-enabled run was blocked by this SDK's Windows environment. CGO is disabled by default, and enabling it reported that `gcc` is absent from PATH.

## Review fix for unread ordinary completions

`server_writer.go` shares the existing response-controller deadline and error-aware flush between SSE and ordinary completions. The JSON path preserves the completion body and records `response_write_failed` when a write fails. A connection receives a regular error response only if the original status and body have not been committed. Successful writes clear the deadline.

`TestServerWriteDeadlineReleasesUnreadCompletion` uses real TCP with an unread response and small writes to fill the TCP window. The next ordinary request must complete and preserve whitespace, newline, and quotes.

- Before the fix, `go test -count=1 -run '^TestServerWriteDeadlineReleasesUnreadCompletion$' -v .` exited 1 after the test reported `unread JSON response retained the generation slot (1 occupied)` at 2.02s.
- After the fix, `go test -count=1 -run '^(TestServerWriteDeadlineReleasesUnreadCompletion|TestServerWriteDeadlineReleasesUnreadStream|TestServerSSEFirstContentThenCancelReleasesSlot|TestServerRealCheckpointParityUsageAndStop|TestServerContextBudgetBoundary)$' -v .` exited 0. Both unread-write tests completed in 0.16s. The real checkpoint still returned identical ordinary and SSE content and usage. Package output was `ok tinygpt 1.109s`.
- `go test -count=10 -run '^TestServerWriteDeadlineReleasesUnread(Completion|Stream)$' .` exited 0, `ok tinygpt 3.861s`. `go test -count=1 -run '^TestServer' .` exited 0, `ok tinygpt 1.424s`. `go vet .` and formatting checks also exited 0.
