# CPU voice protocol v1

All native compute uses CPU. Speech worker and web server are separate Go modules. This is utterance recognition, not partial word recognition.

## Worker (loopback HTTP)

Start executable with `-config <json> -addr 127.0.0.1:0`. Parent supplies random `TINYGPT_VOICE_WORKER_TOKEN`; all routes require `Authorization: Bearer <token>`. First stdout line after ready is JSON `{"url":"http://127.0.0.1:PORT"}`; other logs use stderr. Models load once. Parent terminates its owned process on shutdown.

- GET /healthz -> JSON `{"sample_rate":24000,"listen_busy":false}` (actual TTS sample rate and listen-slot occupancy). Main polls this with a bounded deadline before reopening a canceled microphone stream, avoiding retries that consume live microphone bytes.
- POST /listen: chunked request body is little-endian PCM16, mono, 16000Hz. Enable HTTP/1 full duplex; flush response headers immediately. Response application/x-ndjson, one event per line: `{"type":"speech_start","utterance":1}`, `{"type":"transcript","utterance":1,"text":"你好"}`, or `{"type":"error","utterance":1,"message":"..."}`. IDs increase per connection; speech_start emitted once per utterance before final transcription. Continuous capture/VAD must not stall behind ASR. Bound ASR queue; a newer utterance supersedes an obsolete result. Handle partial PCM/frame boundaries. Maximum utterance 30s; oversize produces explicit error and waits for silence, not automatic multiple replies. One listen session and one native recognition task at a time.
- POST /synthesize: JSON `{"text":"你好"}` uses configured speaker. Raw PCM16 little-endian mono response; `X-Audio-Sample-Rate` header is actual rate, Content-Type application/octet-stream. Max 512 Unicode characters, one native synthesis at a time; busy 429. Check request cancellation in callback, stop writing obsolete output. Stream audio via callback, not a WAV file. Auth/body/shape validation before native calls. No arbitrary client model paths.

Worker config JSON is documented by its implementation/example. It names ASR model/tokens, VAD model, Kokoro model/voices/tokens/lexicon/assets, threads and speaker. Provider must be cpu. Defaults cannot silently download models or use remote APIs.

## Browser / main server

- GET /v1/voice/status, same existing API authorization: `{"enabled":true}` or false (optional message).
- POST /v1/voice/sessions, same authorization: `{"model":"tinygpt-rabbit","messages":[]}`. messages are complete user/assistant pairs from current conversation (zero allowed), <=126 entries. Return `{"ticket":"...","expires_in":30}`. Ticket one-use, 30s lifetime, bounded registry.
- Connect same-origin `/v1/voice/stream?ticket=...`. Exact Origin validation. Tickets aren't long-term keys. One active voice session initially, close/busy explicitly.
- Upstream binary: raw PCM16 mono 16kHz, even byte count, <=4096 bytes/message. Client should send 20–40ms packets. No empty/huge messages or unbounded socket buffering.
- Upstream JSON: `{"type":"interrupt"}`, `{"type":"mute","muted":true}`, `{"type":"played","turn_id":1}`. played only after audio_done and all queued audio actually drained. On mute stop listening and old output; unmute starts a fresh worker listen stream to discard buffered speech. Exit closes socket and microphone tracks.
- Server JSON events: ready {session_id,sample_rate:16000}; speech_start {turn_id}; transcript {turn_id,text}; thinking {turn_id}; answer_delta {turn_id,text}; answer_done {turn_id,finish_reason}; audio_done {turn_id}; turn_done {turn_id}; interrupted {turn_id}; error {turn_id,message}. ready indicates input sample rate. No microphone filenames or raw audio in normal logs.
- During generation, generation_metrics {turn_id,metrics:{completion_tokens,elapsed_ms,tokens_per_second,final}} reports actual sampled tokens and generation-stage wall time (includes prefill and synchronous output, excludes ASR and post-generation audio waiting). Updates are throttled to about 10Hz plus a final snapshot before answer_done. Final token count includes the EOS/profile stop and matches text API completion-token accounting. Metrics do not acknowledge audio playback or commit history; stale turn IDs are discarded as with text.
- Binary downstream: 16-byte header: ASCII TGVA (bytes0..3), uint32LE turn_id (4..7), uint32LE sequence (8..11), uint32LE actual sample_rate (12..15); remaining bytes PCM16 mono. Sequence begins at 0 per turn. Drop older turn IDs and invalid sequence/rate packets, never reinterpret them as current audio. Audio can continue after answer_done; audio_done marks synthesis end, turn_done after playback acknowledgment.
- One socket writer serializes all messages. If outbound queue fills/write deadline expires, cancel session rather than silently dropping audio. Audio is paced near playback rate with limited lead.
- Server session is authoritative for voice history; initializes from posted complete pairs. Append successful user/assistant pair only after valid played acknowledgment. Interrupted/error turns are not included as complete context. UI keeps interrupted text visible but marks it stopped, consistent with existing typed chat behavior.
- New speech_start increments turn_id and cancels previous turn before transcription. A stale worker transcript cannot start old-turn generation. Native operations may complete after cancellation, but old output must never be forwarded.

Speech work cannot run synchronously in the TinyGPT emit callback. Bounded short-sentence queue, max completion128 tokens, same template/context/stop token/slots as existing text chat. Text mode SSE is preserved.
