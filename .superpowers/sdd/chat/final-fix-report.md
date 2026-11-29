# Hidden profile newline stop fix

## Implementation

- `train.go` records the exact sampled profile boundary token in both decoding branches. EOS keeps the boundary marker empty. The boundary remains outside returned token IDs and `Generated`, and it still contributes to `Sampled`.
- `text_stream.go` uses the regular stop matcher on the buffered suffix plus the decoded boundary character. Only the visible portion before a matched stop is eligible for emission. A partial or unmatched stop releases its visible prefix.
- `generation_stream.go` passes the boundary token to finalization and checks cancellation after the final callback. Callback errors and cancellation keep the sampled usage.
- `generation_stream_test.go` exercises the real decoder with controlled logits for greedy and stochastic sampling, ordinary and fallback-byte LF, unmatched and longer prefixes, EOS, CLI token counts, callback failures and cancellation. `server_http_test.go` exercises the actual `rabbit-ascii-4k.json` checkpoint over HTTP with ordinary JSON and SSE.

## RED before implementation

Exit 1.

```powershell
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' test -count=1 -v -run 'TestGenerateStream(ProfileBoundaryStop|FinalizePropagatesCallbackExit)|TestServerRealCheckpointParityUsageAndStop' .
```

```
=== RUN   TestGenerateStreamProfileBoundaryStop
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/rune_newline
    generation_stream_test.go:145: text="." want="" result={FinishReason:stop PromptTokens:1 CompletionTokens:2} err=<nil>
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/byte_newline
    generation_stream_test.go:145: text="." want="" result={FinishReason:stop PromptTokens:1 CompletionTokens:2} err=<nil>
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/unmatched_prefix
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/prefix_longer_than_boundary
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/EOS_is_not_newline
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/rune_newline
    generation_stream_test.go:145: text="." want="" result={FinishReason:stop PromptTokens:1 CompletionTokens:2} err=<nil>
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/byte_newline
    generation_stream_test.go:145: text="." want="" result={FinishReason:stop PromptTokens:1 CompletionTokens:2} err=<nil>
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/unmatched_prefix
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/prefix_longer_than_boundary
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/EOS_is_not_newline
--- FAIL: TestGenerateStreamProfileBoundaryStop (0.00s)
    --- FAIL: TestGenerateStreamProfileBoundaryStop/greedy (0.00s)
        --- FAIL: TestGenerateStreamProfileBoundaryStop/greedy/rune_newline (0.00s)
        --- FAIL: TestGenerateStreamProfileBoundaryStop/greedy/byte_newline (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/unmatched_prefix (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/prefix_longer_than_boundary (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/EOS_is_not_newline (0.00s)
    --- FAIL: TestGenerateStreamProfileBoundaryStop/sampling (0.00s)
        --- FAIL: TestGenerateStreamProfileBoundaryStop/sampling/rune_newline (0.00s)
        --- FAIL: TestGenerateStreamProfileBoundaryStop/sampling/byte_newline (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/unmatched_prefix (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/prefix_longer_than_boundary (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/EOS_is_not_newline (0.00s)
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_emit_error
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_cancellation
    generation_stream_test.go:187: text="." result={FinishReason:stop PromptTokens:1 CompletionTokens:2} err=<nil> wantErr=context canceled
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit/EOS_cancellation
    generation_stream_test.go:187: text="." result={FinishReason:stop PromptTokens:1 CompletionTokens:2} err=<nil> wantErr=context canceled
--- FAIL: TestGenerateStreamFinalizePropagatesCallbackExit (0.00s)
    --- PASS: TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_emit_error (0.00s)
    --- FAIL: TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_cancellation (0.00s)
    --- FAIL: TestGenerateStreamFinalizePropagatesCallbackExit/EOS_cancellation (0.00s)
=== RUN   TestServerRealCheckpointParityUsageAndStop
=== RUN   TestServerRealCheckpointParityUsageAndStop/stop_ending_at_hidden_newline
    server_http_test.go:277: JSON text="我叫乌拉尔的野兔。" finish="stop" usage={PromptTokens:48 CompletionTokens:10 TotalTokens:58}
    server_http_test.go:308: SSE text="我叫乌拉尔的野兔。" finish="stop" usage={PromptTokens:48 CompletionTokens:10 TotalTokens:58}
    server_http_test.go:310: JSON and SSE text="我叫乌拉尔的野兔。" finish="stop" usage={PromptTokens:48 CompletionTokens:10 TotalTokens:58}
=== NAME  TestServerRealCheckpointParityUsageAndStop
    server_http_test.go:318: real checkpoint returned "我叫乌拉尔的野兔。" with {PromptTokens:48 CompletionTokens:10 TotalTokens:58}, matched stream and stopped before the caller's stop sequence
--- FAIL: TestServerRealCheckpointParityUsageAndStop (0.19s)
    --- FAIL: TestServerRealCheckpointParityUsageAndStop/stop_ending_at_hidden_newline (0.02s)
FAIL
FAIL	tinygpt	0.850s
FAIL
```

## GREEN after implementation

Exit 0.

```powershell
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' test -count=1 -v -run 'TestGenerateStream(ProfileBoundaryStop|FinalizePropagatesCallbackExit)|TestServerRealCheckpointParityUsageAndStop' .
```

```
=== RUN   TestGenerateStreamProfileBoundaryStop
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/rune_newline
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/byte_newline
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/unmatched_prefix
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/prefix_longer_than_boundary
=== RUN   TestGenerateStreamProfileBoundaryStop/greedy/EOS_is_not_newline
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/rune_newline
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/byte_newline
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/unmatched_prefix
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/prefix_longer_than_boundary
=== RUN   TestGenerateStreamProfileBoundaryStop/sampling/EOS_is_not_newline
--- PASS: TestGenerateStreamProfileBoundaryStop (0.01s)
    --- PASS: TestGenerateStreamProfileBoundaryStop/greedy (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/rune_newline (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/byte_newline (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/unmatched_prefix (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/prefix_longer_than_boundary (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/greedy/EOS_is_not_newline (0.00s)
    --- PASS: TestGenerateStreamProfileBoundaryStop/sampling (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/rune_newline (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/byte_newline (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/unmatched_prefix (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/prefix_longer_than_boundary (0.00s)
        --- PASS: TestGenerateStreamProfileBoundaryStop/sampling/EOS_is_not_newline (0.00s)
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_emit_error
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_cancellation
=== RUN   TestGenerateStreamFinalizePropagatesCallbackExit/EOS_cancellation
--- PASS: TestGenerateStreamFinalizePropagatesCallbackExit (0.00s)
    --- PASS: TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_emit_error (0.00s)
    --- PASS: TestGenerateStreamFinalizePropagatesCallbackExit/profile_boundary_cancellation (0.00s)
    --- PASS: TestGenerateStreamFinalizePropagatesCallbackExit/EOS_cancellation (0.00s)
=== RUN   TestServerRealCheckpointParityUsageAndStop
=== RUN   TestServerRealCheckpointParityUsageAndStop/stop_ending_at_hidden_newline
    server_http_test.go:310: JSON and SSE text="我叫乌拉尔的野兔" finish="stop" usage={PromptTokens:48 CompletionTokens:10 TotalTokens:58}
=== NAME  TestServerRealCheckpointParityUsageAndStop
    server_http_test.go:318: real checkpoint returned "我叫乌拉尔的野兔。" with {PromptTokens:48 CompletionTokens:10 TotalTokens:58}, matched stream and stopped before the caller's stop sequence
--- PASS: TestServerRealCheckpointParityUsageAndStop (0.19s)
    --- PASS: TestServerRealCheckpointParityUsageAndStop/stop_ending_at_hidden_newline (0.03s)
PASS
ok  	tinygpt	0.831s
```

## Full Go suite and CLI

Exit 0 for both commands.

```powershell
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' test -count=1 ./...
```

```
ok  	tinygpt	4.047s
ok  	tinygpt/cmd/bnu-import	1.440s
ok  	tinygpt/cmd/corpus	1.334s
?   	tinygpt/cmd/persona	[no test files]
?   	tinygpt/cmd/protocol-data	[no test files]
ok  	tinygpt/cmd/reasoning-data	1.362s
ok  	tinygpt/internal/reasoning	1.290s
```

```powershell
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' run . chat -model out/rabbit-ascii-4k.json -greedy -question '你是谁？'
```

```
我叫乌拉尔的野兔。
```

Static checks exited 0 with no output.

```powershell
& 'C:\Users\zx187\go\go1.27.2\bin\go.exe' vet ./...
& 'C:\Users\zx187\go\go1.27.2\bin\gofmt.exe' -l train.go generation_stream.go text_stream.go generation_stream_test.go server_http_test.go
```

The HTTP regression ran through an isolated test server. The coordinating task owns the live process and its restart.

