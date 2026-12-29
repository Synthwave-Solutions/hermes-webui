# Conversation controls

Choose Chat or Super agent above the conversation. The choice uses the existing
session chat_mode contract: normal or super. A selection before chat creation
is staged for the new session; an existing conversation persists through the
session mode endpoint. Session navigation cannot apply a late mode reply to a
different conversation.

The microphone dictates text into the draft. The waveform opens Voice mode,
with mute, push-to-talk and speech interruption. Provider setup and billing stay
in administrator documentation; the conversation control uses a neutral label.
Connections use a plug icon and My approvals uses a shield with a check mark.

Open **Connectors** beside the message field to see which accounts you have
connected and which ones the agent may use in this conversation. Use **Connect**
or **Reconnect** for account authorization. Use the switch beside an application to turn that connection on or off
for the current conversation. Your choice applies from the next turn, survives
a reload and is personal to you in a shared chat. Turning a connector off keeps
the account linked. The chat mode, allowed tools and provider approvals still apply.

Filter **Connectors** by **MCP**, **CLI** or **API**, or search across the full list.
One integration can support multiple interfaces. Profile entries show their source
and configuration status. A local CLI installation or a configured endpoint alone
does not establish account sign-in. Use the account controls for personal connections.

Application logos identify connections across the three filters. Utilities without an
application logo show initials. Each switch controls the indicated interface, including
MCP tools, terminal commands, API toolsets and model providers. You can save a
preference for an unavailable connection. The profile and account status underneath
the name show what is currently available. If you switch off the API serving your
conversation model, select another provider or switch the API back on to continue.

## Galaxy Watch

The watch opens a Dutch, round-screen view automatically on wearable browsers and
compact square touch screens. Add `?watch=1` to the WebUI or an existing conversation
URL to open it explicitly. The dedicated /watch address loads the watch shell directly. **Meer → Volledige chat** opens the regular interface,
including approvals. Opening a conversation link resumes that chat. **Spreek**, **Typ**, and the separate **SynthPulse dicteren** launcher start a new
chat when the message is sent, even while earlier work continues. For a follow-up,
open **Chats → Reageer** and use **Dicteer** to add speech to that reply.

With **SynthPulse Live** assigned to the Watch Home button, a double press opens a
Dutch Live conversation. Speak when **Ik luister** appears. Double-pressing during
the same call keeps it open. After **Ophangen**, the next double press starts a
fresh conversation. If Live cannot connect, the Watch offers a manual retry.

Tap **Spreek**, speak, then tap **Klaar** to submit. Browser speech recognition can
also submit at the end of an utterance. **Typ** supports the watch keyboard's
dictation. The usual authenticated chat engine, tool permissions and approvals
apply. A watch-only turn instruction asks the agent to execute routine steps
independently and give a brief spoken Dutch result. The watch checks the run
journal and outstanding delegation when the page becomes visible again. It
preserves a final answer for reading and offers **Luister** if autoplay is blocked.
Use **Meer → Voorlezen** to switch automatic playback off on this device.

On the watch, recordings upload in ordered fragments while you speak. A local
transcriber can show a provisional transcript. Only the final transcript enters
the draft or starts a turn. If the fragment upload drops, the browser can retry
with the original recording. The paired Dictation launcher opens an editable
draft and the regular home microphone submits a spoken turn. Active chats
receive visible reply text over a dedicated view of the authenticated stream.
After the run finishes, server playback prepares the following passage while
the first sentence plays. Live warms up without opening a microphone or call.

Playback prefers an installed Dutch browser voice. The optional server fallback
uses a local Piper installation at `~/.local/share/hermes-webui/watch-voice/venv/bin/piper`
with the Dutch `nl_NL-pim-medium.onnx` voice and its same-named JSON configuration
beside it in the watch-voice folder. Install piper-tts in that dedicated venv and
use the published Rhasspy Piper voice files and model card. Set
`HERMES_WEBUI_WATCH_VOICE_DIR` to use another installation directory. The ordinary
TTS endpoint retains its authentication, rate limit and deployment audio policy.

**Live** opens an authenticated OpenAI Realtime audio session on an explicit tap.
It supports a two-way Dutch conversation and the existing managed work controls.
A task link opens the underlying chat for progress and approvals. Hanging up or
putting the browser in the background releases the microphone. A failed initial
connection falls back to ordinary dictation without replaying any work request.
The live speech model uses API billing. Background work uses the normal session
model and routing policy.

For local transcription on a host with a separate Python runtime, install
faster-whisper in the dedicated speech environment and cache the small multilingual
model there. Point the WebUI service's supported HERMES_LOCAL_STT_COMMAND at that
interpreter and scripts/watch_local_transcribe.py with {input_path} and {output_dir}.

On Linux the optional user unit `deploy/synthpulse-watch-stt.service` preloads
the same local model once and serves recordings over a private Unix socket.
Dutch watch recordings skip automatic language detection. Other recordings
keep automatic detection. Recordings longer than 90 seconds use batched
large-v3-turbo instead, one at a time. Keep both models in the `models` folder
next to the speech environment, not in `~/.cache`, where a cleanup can remove them.
The command adapter still runs standalone when the service is absent. With
the paths shown above, install the unit under `~/.config/systemd/user/` and
run `systemctl --user enable --now synthpulse-watch-stt.service`. The warm
service keeps the model resident. To release its memory, disable and stop it.
