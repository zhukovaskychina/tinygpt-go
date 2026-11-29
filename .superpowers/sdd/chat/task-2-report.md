# Task 2 generation core

Implemented generation_stream.go and text_stream.go, and refactored train.go to a shared decodeRun loop. CLI wraps it with Background/no callback; HTTP uses cancellable private cached inference with a synchronous callback. Prompt processing and each selection check cancellation. Sampled counts include hidden EOS/profile/string stops. UTF-8 bytes and stop-prefix text are held until safe to emit. BuildChatPrefix retains complete history and never silently crops. strict_json.go rejects duplicate decoded keys, invalid UTF-8 and unpaired surrogate escapes before checkpoint parsing; literal replacement characters remain valid input.

TDD: initial `go test ./...` failed on missing new stream APIs. After implementation, Go fmt and full `go test ./...` exited0 (root package5.137s on final core revision; other packages passed). Tests cover real model core parity/cancellation, byte-level Chinese stop, partial stop flush, incomplete bytes, callback error, exact prompt framing, malformed JSON and escaped duplicate keys. No checkpoint values changed.

Independent scope review core-review.md approved spec and code quality; seven focused tests passed. ASCII surrogate issue from ascii-review.md fixed/reviewed. Real HTTP incremental timing, SDK and browser verification are task4 and have not been claimed here.

Additional requirement check: isolated owning-file go test -v -run '^TestRealCheckpointStopsComputingAfterFirstDelta$' passed. Actual out/rabbit-ascii-4k.json generated 我叫乌拉尔的野兔。 with 10 sampled tokens; cancelling inside first delta returned 我 with exactly1 sampled token and context.Canceled. Root package/server was still being implemented, so explicit source list isolated this new test without touching backend files.
