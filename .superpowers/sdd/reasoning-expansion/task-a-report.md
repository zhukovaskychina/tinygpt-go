# Task A · Exact `train-chat` continuation

## CLI contract

- `-save-state` writes a version 1 Adam companion at `<checkpoint>.adam.json` for every snapshot and the final checkpoint. The inference checkpoint retains its existing v1 or v2 format.
- `-resume-state <companion>` requires `-init <matching checkpoint>` and `-tokenizer-from-init`. Layer growth and a separate vocabulary inventory are incompatible with exact resume. A plain `-init` starts new Adam and sampler state, including when switching datasets between phases.
- Pass the same raw dataset and persona and the same `-seed`, `-batch`, `-workers`, `-final-answer-weight`, and `-lr` used by the saved run. Their original paths may change if the contents are identical. The payload exposes these values for inspection. Logging, snapshot and loss-monitoring intervals may change.
- `-steps` counts additional updates. The CLI reports `resumed_step`, `additional_steps`, and `target_step`. Per-update logs and snapshot suffixes use global update numbers. Supply `-save-state` on the resumed command to keep saving companions.

```powershell
./tinygpt.exe train-chat -data train.jsonl -persona persona.json -dim 64 -layers 3 -batch 8 -workers 4 -seed 42 -lr 0.003 -steps 1000 -out stage1.json -save-state
./tinygpt.exe train-chat -data train.jsonl -persona persona.json -dim 64 -layers 3 -batch 8 -workers 4 -seed 42 -lr 0.003 -steps 500 -out stage2.json -init stage1.json -tokenizer-from-init -resume-state stage1.json.adam.json -save-state
```

The payload stores ordered first and second moments, global step, learning rate, training options and SHA-256 of the exact saved checkpoint. The envelope verifies the exact payload bytes before interpreting them. The loader rejects malformed, missing, duplicate, unknown and null values, invalid moments, invalid or overflowing counters, and mismatched inputs. The original config and ordered-tokenizer checks still run. The checkpoint and persona byte parsers are shared with existing callers so the hashed bytes are precisely the bytes read by training. The dataset hash comes from the same stream used to read the JSONL rows.

Resume replays the two category-balanced `Intn` calls for each completed sample, with the original bounds and ordering. Its startup work grows with saved update count times batch size. Separate initialization and loss-monitoring RNGs keep their original behavior. Exact across hardware or Go versions was not independently measured. The checksum detects modification, with no signing or authentication.

The opt-in path protects input files and the paired output paths through canonical alias and hardlink checks. It stages both outputs and serializes publication of each pair with a short-lived `<checkpoint>.adam.json.lock` directory. The two renames cannot form a single filesystem transaction. If the process is killed during publication, a stale or absent companion prevents exact resume against changed checkpoint bytes. A stale lock directory from an interrupted publisher can be removed after confirming that publisher has exited. Keep each pair together and let one training command own its destination.

## Verification

RED before implementation

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test . -run '^TestTrainChatState' -count=1
```

Exit 1. The four initial regressions reported `flag provided but not defined: -save-state`.

RED before adding the publish lock

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test . -run '^TestTrainChatStateSaveFailurePreservesCheckpoint$' -count=1
```

Exit 1. The command published to a locked destination and the test reported `wanted explicit publish conflict, got <nil>`.

GREEN after implementation

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test . -run '^TestTrainChatState' -count=1 -v
```

```text
--- PASS: TestTrainChatStateExactContinuation (1.25s)
--- PASS: TestTrainChatStateRejectsMismatchedInputs (0.41s)
--- PASS: TestTrainChatStateRejectsCorruptFormat (0.56s)
--- PASS: TestTrainChatStateProtectsInputPaths (0.14s)
--- PASS: TestTrainChatStateSaveFailurePreservesCheckpoint (0.20s)
ok      tinygpt  3.096s
```

The v2 test used category-balanced sampling with five rows in uneven groups, batch 3 and two workers. A continuous four-update run matched two plus two updates byte-for-byte for model weights and state. Absolute step 3 snapshot pairs also matched. The next selected batch and step 5 artifacts matched. Changing the monitoring sample and log intervals had no impact. The weights-only path behaved differently from exact resume, and state files appeared only with `-save-state`.

An independently built CLI executable in `%TEMP%` trained a fresh v1 fixture and ran the same four-vs-two-plus-two comparison. The CLI printed `resumed_step=2 additional_steps=2 target_step=4`. Both model files matched SHA-256 `656ED67AE28B010D43AD6CA042E4DDEEC97C314722E5FE04A13C482E5C87D8DE`, and both companions matched SHA-256 `5FB4F03F1E1F5D6DF88D3C7A81694AE608F94FD14AF82DA1E49C3794B2C20A27`. Production checkpoint files were untouched. The existing TinyGPT server was still PID 85964, initially started on November 27, 2026 at 22:18:14 local time.

```powershell
& 'C:/Users/zx187/go/go1.27.2/bin/go.exe' test ./... -count=1
```

Exit 0 after the diagnostics generator changes were available. The main package passed in 6.234s and all packages passed, including `tinygpt/cmd/reasoning-diagnostics` in 2.124s and `tinygpt/internal/reasoning` in 1.223s.
