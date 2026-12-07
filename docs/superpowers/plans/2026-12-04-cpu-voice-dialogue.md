# CPU Voice Dialogue Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. User authorized implementation in this session; continue without another approval gate.

**Goal:** Add continuous microphone capture, automatic speech turns, TinyGPT responses, CPU speech synthesis, continuous playback and interruption to the existing Go web chat.

**Architecture:** Keep the root Go module's default build free of CGO. A managed, optional Go subprocess in the separate speech-worker module owns CPU-only sherpa-onnx VAD/ASR/TTS; the existing Gin server owns authenticated voice sessions, shared TinyGPT generation and history. A same-origin WebSocket carries microphone PCM up and text/control/audio down.

**Tech Stack:** Existing Go/Gin, github.com/coder/websocket, separate sherpa-onnx Go worker, browser AudioWorklet.

**Spec:** docs/logs/2026-12-04-cpu-voice-integration-assessment.md, stage two; exact interfaces in docs/voice-protocol.md.

## Global Constraints

- CPU-only, no Python service, no training, no edits to published out/*.json weights.
- Preserve copied existing user modifications; do not commit, push or deploy.
- Root go build ./..., go vet ./..., go test ./... remain runnable without CGO or model downloads.
- VAD plus utterance-based ASR is explicitly not incremental word-by-word recognition.
- Continuous listening, automatic reply and playback; confirmed new speech interrupts old generation/playback.
- All queues/timeouts bounded, native inference cancellation limits disclosed and tested.

## Review Focus

- Microphone data at 44.1/48kHz must be genuinely resampled; transport boundaries cannot distort samples.
- Late old-turn audio must not play after interrupt, mute, exit or conversation switch.
- Text generation completion is not playback completion; history commits after acknowledged playback.
- Authentication, exact Origin, expiring single-use tickets, session capacity and slow clients.
- Native worker model/startup errors must not break ordinary text chat or leak processes.

## Task 1: CPU speech worker

Files: speech-worker/go.mod, worker Go source/tests/config, scripts/prepare-voice.ps1.
Interfaces: docs/voice-protocol.md worker HTTP contract.
- [x] Write protocol/bounds tests and demonstrate missing behavior.
- [x] Implement permanent CPU model loading, VAD/ASR streaming listen and TTS PCM HTTP streams with token authentication, cancellation and capacity bounds.
- [x] Pin runtime, stage local compiler/DLLs/models in ignored out/voice-runtime; build and run CPU worker; retain timings and hashes.
- [x] Verify real Chinese recognition and synthesis, plus worker focused tests.

## Task 2: Main server voice sessions

Files: internal/server/server_voice*.go, server_cli.go, minimal server_http.go routes/embedded files, root go.mod/go.sum.
Interfaces: docs/voice-protocol.md browser protocol, shared existing GenerateStream/model/templates/slots.
- [x] Add failing real HTTP/WebSocket tests for tickets, two turns, cancel and out-of-date output.
- [x] Implement optional managed worker client/lifecycle, health and flags; ticket creation and same-origin WebSocket session.
- [x] Implement one turn pipeline with UTF-8 short-sentence queue and a single socket writer; bounded audio pacing and playback acknowledgement.
- [x] Pass focused tests including authentication, disconnect/cancel and bounded microphone handoff.

## Task 3: Browser continuous audio mode

Files: web/voice.js, web/audio-worklet.js, focused Node tests, surgical app.js/index.html/styles.css integration.
Interfaces: docs/voice-protocol.md; existing conversation attempts/history.
- [x] Test genuine resampling, PCM packets, stale turns, stop/cleanup, permission failures and playback completion.
- [x] Implement one-click voice panel, microphone capture, WS send, PCM playback, mute/interruption/exit and transcript/history integration.
- [x] Verify Node tests, source syntax and actual browser layout/interaction with synthetic microphone.

## Task 4: Integrated verification and handoff

- [x] Run root build/vet/tests and all existing frontend Node tests; independently review task changes and fix material findings.
- [x] Exercise actual CPU VAD -> ASR -> existing TinyGPT -> TTS -> audio stream using real speech fixtures, multiple turns and automatic interruption. Record cold/warm timings separately and retain raw artifacts.
- [x] Update docs/web-serving.md, a new docs/logs/ implementation record and this checklist. Physical microphone/echo tests explicitly unverified.

## Isolation and preflight

Worktree: D:/codex/worktrees/cpu-voice-dialogue/tinygpt-go on codex/cpu-voice-dialogue. Existing tracked modifications and server Debug assets copied from original checkout; default chat checkpoint copied read-only as a fixture. Original checkout untouched.

| Surfaces | Contract check |
|---|---|
| Worker / main | HTTP protocol is the boundary; worker does not import root internal packages. |
| Main / browser | JSON events and 16-byte audio header fixed in voice-protocol.md before implementation. |
| Browser / existing app | app.js remains sole owner of persisted conversation attempts. |
| Worker self-consistency | separate module/native runtime; main default CGO remains disabled. |
| Main self-consistency | model and history stay server owned within voice session; single socket writer. |
| Browser self-consistency | microphone capture lifecycle separate from output completion. |

Ruling: Native audio code is isolated in a subprocess rather than replacing TinyGPT model code; if native cancellation is delayed, discard obsolete output and preserve capacity limits.
