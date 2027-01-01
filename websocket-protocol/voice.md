{% raw %}
<!-- One namespace of the CAR WebSocket Protocol Reference (../websocket-protocol.md). Each `### ` section below is listed, in order, by an include line in that file; scripts/lib/ws_protocol.py reassembles the whole reference for every tool that reads it. A new `### ` section needs a matching include line there, or every check fails. -->
[← CAR WebSocket Protocol Reference](../websocket-protocol.md)

### voice

#### `voice.prepare_parakeet`
- **Params**: `{}`
- **Returns**: prep status — downloads the Parakeet TDT model on first call (~600 MB)

#### `voice.prepare_diarizer`
- **Params**: `{}`
- **Returns**: prep status — downloads the diarization model

#### `voice.transcribe_stream.start`
- **Params**: `{ session_id: string, audio_source: object, options?: object }`
- **Returns**: `{ session_id: string, status: string, ... }`
- Pushes `voice.event` notifications with partials and finals.
- A `session_id` that starts with `meeting:` is reserved for a meeting's audio and is refused for every caller, in any letter case and with leading spaces, whether or not that meeting exists. Use `meeting.start` to record a meeting.
- `options.provider` selects the streaming STT backend. Default is the in-process pipeline (whisper.cpp / VPIO / Apple Speech). `"elevenlabs"` routes pushed PCM through ElevenLabs' Realtime STT websocket — only meaningful with `audio_source.kind = "pcm_push"` and 1 channel; requires `ELEVENLABS_API_KEY` in env, config, or keychain. `"local"` is the explicit form of the default. Unknown values are rejected at start time.

#### `voice.transcribe_stream.push`
- **Params**: `{ session_id: string, pcm_b64: string }` — base64-encoded 16-bit signed PCM
- **Returns**: `{ accepted: true }`. The transcript arrives as `voice.event` notifications.
- Refuses a `meeting:` session. Use `meeting.push_audio` for a meeting's call audio.

#### `voice.transcribe_stream.stop`
- **Params**: `{ session_id: string }`
- **Returns**: `{ session_id: string, stopped: true }`. The transcript arrives as `voice.event` notifications.
- Refuses a `meeting:` session, which keeps running. Use `meeting.stop` to stop a meeting.

#### `voice.tts_stream.start`
- **Params**: `{ stream_id: string, text: string, options?: object }`
- **Returns**: `{ stream_id: string, binary_frames: boolean }`
- Begins streaming TTS synthesis. Provider-agnostic — dispatches through the configured `Speaker` (`build_tts_speaker(&config)`); any provider with the default `synth_stream` trait method emits one final chunk, providers that override it (e.g. ElevenLabs `/stream`) emit chunks as they arrive.
- `options`:
  - `provider`: `"elevenlabs"` | `"local"` | `"kokoro"` | `"apple_speech"`. Default uses the platform default from `VoiceConfig`.
  - `voice_id`: provider-specific voice id. ElevenLabs is the only provider that consumes this today; other providers ignore it.
  - `binary_frames`: when `true`, audio chunks ride as CAR binary frames (type `0x02`, see below) and JSON `tts_chunk` events are suppressed. The `stream_id` MUST be a 32-char lowercase hex UUID (no dashes) in this mode — the binary header needs raw UUID bytes.
- Pushes `voice.event` notifications with `type = "tts_chunk"` carrying `{ stream_id, seq, audio_b64, format: "mp3" | "wav", is_final }` when `binary_frames = false`.

#### `voice.tts_stream.cancel`
- **Params**: `{ stream_id: string }`
- **Returns**: `{ stream_id, cancelled: boolean }`
- Aborts an in-flight TTS stream. Idempotent: unknown ids return `{cancelled: false}` rather than an error so callers can race cancellation against natural completion. This is the barge-in path.

#### `voice.tts_stream.list`
- **Params**: `{}`
- **Returns**: `{ streams: [stream_id, ...] }`

#### `voice.sessions.list`
- **Params**: `{}`
- **Returns**: `{ sessions: [session_id, ...] }`
- Leaves out the sessions a meeting is recording with. Use `meeting.list` to see meetings.

#### `voice.providers.list`
- **Params**: `{}`
- **Returns**: `[ { id: string, kind: "stt" | "tts", available: boolean, description: string }, ... ]`
- Stateless. Enumerates STT/TTS providers compiled into the server binary. `available` reflects build-time presence (cfg-target, build features). Runtime readiness — API key set, permission granted (e.g. `apple_speech` requires `SFSpeechRecognizer.requestAuthorization`), model downloaded — surfaces only when the caller actually exercises that provider.

#### `voice.enroll_speaker`
- **Params**: `{ label: string, audio: object }`
- **Returns**: enrollment success indicator

#### `voice.list_enrollments`
- **Params**: `{}`
- **Returns**: enrolled speaker labels

#### `voice.remove_enrollment`
- **Params**: `{ label: string }`
- **Returns**: `{ label: string, removed: boolean }`. `removed` is `false` when no enrollment has that label; nothing is deleted then. An invalid label is an error.

#### `voice.dispatch_turn`
- **Params**: `{ utterance: string, session_id?: string, config_overlay?: string, sidecar_timeout_ms?: number }`
- **Returns**: `{ turn_id: number }` — minted once the utterance is routed (see **Routing**)
- Two-track sidecar pattern: a fast inference (`prefer_fast: true`) streams text deltas while a parallel sidecar runs to completion. Tool-likely utterances (email/calendar/search) skip the fast track and play a hardcoded bridge phrase via `voice.event` while only the sidecar runs (the "STRUCTURAL HALLUCINATION FIX" — prevents the fast model from inventing tool data).
- Pushes `voice.event` notifications carrying `voice.turn.*` payloads (see below).
- `config_overlay` overrides the voice-context prompt overlay; an empty string disables it. Omit to use the built-in default.
- `sidecar_timeout_ms` defaults to 30000.
- **Routing**: where the OS's on-device model (Apple FoundationModels) is available, the utterance is classified on it by guided generation before dispatch (~0.4 s, at most ~2 s); a refusal, failure or timeout routes the turn as tool-likely (a bridge phrase). Without an OS model, keyword matching decides. Voice never uses a hosted or CAR-bundled model for this.
- **Superseded**: a dispatch overtaken while it is being classified — by a newer `voice.dispatch_turn` or `voice.cancel_turn` — returns an error (`voice turn superseded …`) and dispatches nothing.

#### `voice.cancel_turn`
- **Params**: `{}`
- **Returns**: `{ cancelled: true }`
- Cancels the in-flight voice turn. Idempotent. Bumps the stored turn id so any in-flight sidecar result is dropped at its arrival gate (race-recovery on barge-in).

#### `voice.prewarm_turn`
- **Params**: `{}`
- **Returns**: `{ prewarmed: true }`
- Issues a 1-token probe with `prefer_fast: true` so the fast model is loaded into memory before the first user turn. Best-effort and idempotent — call at session start so the first turn meets the <500ms first-audio target.

### `voice.event`
Pushed during active `meeting.*`, `voice.transcribe_stream.*`, and `voice.tts_stream.*` sessions. Payload includes transcript segments, partials, finals, source identifiers, and TTS chunk metadata (`type = "tts_chunk"` carrying `{ stream_id, seq, audio_b64, format, is_final }`).

Stopping a microphone stream, a stream of pushed audio that CAR transcribes on this machine, or a meeting's microphone is graceful: capture is cut at the stop, the speech segment open at that moment is transcribed, and speech-to-text already in progress gets until a deadline (30 s by default) to finish, so the stop can take that long to answer. A transcription still running when the deadline passes is not interrupted: it ends on its own, its text is not sent, and it can delay the first transcript of the next stream. A speech segment that was captured but not transcribed is reported as `{ "type": "segment_incomplete", "segments": u64, "duration_ms": u64, "reason": "stt_deadline" | "stt_backlog_full" | "stt_failed" }` instead of disappearing: `stt_deadline` when the deadline passed, `stt_backlog_full` when speech-to-text was too far behind to take the segment, `stt_failed` when the speech-to-text worker ended early. The notice travels in the same event queue as transcripts. One that cannot be queued while the stream runs is sent again at the stop; the stop waits up to 5 seconds to hand it over, and a client that has stopped reading events by then does not get it. The count is an upper bound, because a segment whose transcript went out just as the deadline passed can be counted too. A segment whose transcription returns an error arrives as a transcript whose text starts with `[stt-error]`, not as `segment_incomplete`. Speech that starts and ends inside the first 1.5 seconds of a pushed-audio stream, while the level detector is still calibrating, is not detected on its own. It reaches speech-to-text only as part of a segment that starts within the next two seconds. System audio capture on Windows is unchanged: it still stops at once, and the words being transcribed at that moment can be lost. System audio capture on macOS sends raw audio and no transcript. Stopping a stream of pushed audio that goes to ElevenLabs sends the audio already queued, closes the connection, and forwards what ElevenLabs still sends until it closes its side. The stop waits up to 30 seconds for that, then drops the connection: audio not sent by then is lost and no `segment_incomplete` is pushed for it. CAR has not verified whether ElevenLabs sends a last transcript after CAR closes the connection.

CAR's daemon client, which the `car` CLI and the Node, Python and UniFFI bindings use, waits at least 45 seconds for the answer to `voice.transcribe_stream.stop`, 90 seconds for `meeting.stop` (a meeting stops its audio sources at the same time, so its stop takes as long as its slowest source), and 300 seconds for `meeting.import`. For each source those stop waits cover the 30-second deadline and the up to 5 seconds a stop waits to deliver a `segment_incomplete` notice. A `meeting.stop` with `summarize: true` does not wait for the summary, so the summary is not part of the wait. The waits do not cover steps that have no time limit of their own: an audio device that hangs while it closes, or a disk that stalls while the transcript is written. A client with its own reply deadline needs to allow as long, or it can give up on a stop that is still finishing.

A microphone stream that cannot open its device within 5 seconds fails `voice.transcribe_stream.start` (and a meeting's start) with a capture error instead of returning a stream that hears nothing. A meeting whose start fails on one audio source stops the sources it had already started. If the device reports an error after the stream started, `{ "type": "capture_failed", "reason": string }` is pushed when the event queue has room (it is not retried). It can be pushed more than once, the stream stays open, and audio after it may not be heard, so stop the stream and start a new one.


{% endraw %}
