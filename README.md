# Local AI Desktop Agent

A local, voice-controlled AI desktop agent for Linux, built from scratch on top of
[Ollama](https://ollama.com). No cloud APIs — everything runs on-device.

## Features

- **Chat + tool-calling** (`agent.py`) — run shell commands, read/write files, open
  applications, open URLs / web search, via a local LLM (`qwen2.5:3b`).
- **Screen vision + control** (`vision_agent.py`, `screen.py`, `input_control.py`) —
  takes screenshots (via the XDG desktop portal, Wayland-safe) and drives the mouse/
  keyboard (via `ydotool`) using a local vision model (`qwen2.5vl:3b`).
- **Voice interaction** (`voice_agent.py`, `voice.py`, `wake_word.py`) — wake-word
  activation ("Hey Jarvis"), speech-to-text (faster-whisper), and text-to-speech
  (Piper), wired into the same tool-calling agent.

## Setup

### 1. Prerequisites

- Linux with a graphical desktop session. Built and tested on Ubuntu + GNOME on
  **Wayland** — this matters because Wayland blocks legacy X11 tools like `xdotool`
  and direct screenshot APIs; this project uses Wayland-safe alternatives instead
  (`ydotool` for input, the XDG desktop portal for screenshots).
- [Ollama](https://ollama.com) installed and running (`systemctl status ollama`
  should show `active`).
- `gio` and `xdg-open` — used to launch applications and open URLs/browser
  searches. Preinstalled on GNOME-based distros.
- An NVIDIA/AMD GPU is optional but strongly recommended. A 3B text model and a 3B
  vision model both run on CPU, but generation is much faster on GPU. If you have
  an NVIDIA GPU with Secure Boot enabled, see the **NVIDIA + Secure Boot** note
  below — this was the single trickiest part of the whole setup.

### 2. Install and configure `ydotool` (keyboard/mouse automation)

`ydotool` needs its daemon running and your user in the `input` group:

```bash
sudo apt install ydotool
sudo usermod -aG input $USER
```

**Log out and back in** (group membership only takes effect on a fresh login).
Then start the daemon (it must be running for any click/type/key action to work):

```bash
ydotoold &
```

To avoid starting it manually every session, add it to your desktop's autostart,
or extend the systemd service below to also launch `ydotoold` first.

### 3. Pull the local models

```bash
ollama pull qwen2.5:3b      # text + tool-calling (chat agent)
ollama pull qwen2.5vl:3b    # vision (screen agent) — NOTE: no native tool-calling
                             # support, which is why vision_agent.py parses JSON
                             # actions out of plain text instead of using Ollama's
                             # `tools` parameter.
```

### 4. Python environment

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

If `pip install` fails on `av` with a missing-library error (`libavutil`,
`libavcodec`, ...), your distro's `ffmpeg` dev headers aren't installed — but you
likely don't need to fix that: `voice.py` deliberately avoids feeding audio files
directly into faster-whisper (which goes through `av`/PyAV) and instead loads audio
via `soundfile` into a raw numpy array, sidestepping the issue entirely. Just make
sure `av==19.1.0` (pinned in `requirements.txt`) installs via prebuilt wheel, which
it should on common platforms.

### 5. Voice model (Piper TTS)

Download a voice model into `voices/`:

```bash
mkdir -p voices
curl -L -o voices/en_US-amy-medium.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx
curl -L -o voices/en_US-amy-medium.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json
```

Whisper (`faster-whisper`, model size `medium` by default — see **Tuning** below)
and the wake-word model (`openwakeword`, `hey_jarvis` by default) download
automatically on first run.

### 6. Microphone gain (if transcription comes out garbled)

If Whisper transcribes nonsense or detects the wrong language even though you can
clearly hear your own voice played back, your mic input is almost certainly
**clipping** (gain too hot). Check and fix with `alsamixer` or:

```bash
amixer -c 0 sget Capture              # check current Capture level
amixer -c 0 sget 'Internal Mic Boost' # check current boost level
amixer -c 0 sset 'Internal Mic Boost' 0%   # lower if it's maxed out
```

A quick sanity check — record 5s, then inspect levels:

```bash
arecord -D default -c 1 -r 16000 -f S16_LE -d 5 /tmp/mic_test.wav
./venv/bin/python3 -c "
import soundfile as sf, numpy as np
audio, sr = sf.read('/tmp/mic_test.wav', dtype='float32')
print('mean abs:', np.abs(audio).mean())  # want roughly 0.01-0.2, not >0.5
"
```

### 7. Screenshot permission (first run of `vision_agent.py` only)

The first time `screen.py` requests a screenshot via the XDG portal, your desktop
will show a one-time consent dialog ("Share your screen?" or similar) — approve it.
This is a Wayland security feature, not a bug.

## Usage

```bash
./venv/bin/python3 agent.py          # text chat + tools
./venv/bin/python3 vision_agent.py   # screen vision + control
./venv/bin/python3 voice_agent.py    # voice agent (say "Hey Jarvis")
```

### Voice agent flow

1. Say **"Hey Jarvis"** — the agent is otherwise silently listening in a lightweight
   wake-word model only (no transcription happens until triggered).
2. It replies "Yes?" and starts listening for your command.
3. After answering, it stays "awake" for a couple more turns so you can chain
   follow-up commands without repeating the wake word (falls back to sleep after
   ~2 consecutive silences, tunable via `STAY_AWAKE_MISSES` in `voice_agent.py`).
4. Say "exit", "quit", or "stop listening" to end the session entirely.

## Autostart (systemd user service)

`jarvis-voice-agent.service` runs `voice_agent.py` in the background and starts it
automatically on login — no terminal window needed.

```bash
# edit WorkingDirectory/ExecStart inside the file first if your clone path differs
cp jarvis-voice-agent.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now jarvis-voice-agent.service
```

Useful commands:

```bash
journalctl --user -u jarvis-voice-agent.service -f   # watch logs live
systemctl --user restart jarvis-voice-agent.service  # restart
systemctl --user stop jarvis-voice-agent.service     # stop
systemctl --user disable jarvis-voice-agent.service   # turn off autostart
```

The service depends on `graphical-session.target`, so it only starts once you're
actually logged into your desktop (needed for mic/speaker access via
PipeWire/PulseAudio and for `WAYLAND_DISPLAY`/`DBUS_SESSION_BUS_ADDRESS`). It does
**not** need `loginctl enable-linger` — that would try to start it before your
desktop session exists, which just produces repeated failed restarts until login.

## NVIDIA GPU + Secure Boot

If you have an NVIDIA GPU and Secure Boot enabled, loading the proprietary kernel
module requires enrolling a **MOK (Machine Owner Key)**, or `nvidia-smi` will fail
and the driver silently won't load (symptoms: slow CPU-only inference, and
sometimes an undetected second monitor too, if the display depends on the GPU).

```bash
sudo mokutil --import /var/lib/shim-signed/mok/MOK.der   # set a one-time password
sudo reboot
```

On reboot, a **blue "MOK Management" screen** appears before your OS boots:
**Enroll MOK → Continue → Yes → (enter the password you just set) → reboot**.
If you miss this screen or pick the wrong option, the module stays unloaded — just
re-run the `mokutil --import` command and reboot again.

Verify after rebooting:

```bash
nvidia-smi                 # should list your GPU
lsmod | grep nvidia         # should show nvidia, nvidia_drm, nvidia_modeset, nvidia_uvm
ollama ps                  # should show "100% GPU" for a loaded model's PROCESSOR column
```

## Tuning

| Setting | Where | Default | Notes |
|---|---|---|---|
| LLM model | `MODEL` in `agent.py` | `qwen2.5:3b` | Any Ollama model with tool-calling support works. |
| Vision model | `VISION_MODEL` in `vision_agent.py` | `qwen2.5vl:3b` | Must accept image input; tool-calling not required (uses prompt-JSON instead). |
| Whisper model size | `WHISPER_MODEL_SIZE` in `voice.py` | `medium` | `base`/`small` are faster but noticeably less accurate — `medium` was the first size that transcribed complex sentences correctly in testing. Bigger = slower on CPU. |
| Max reply length | `num_predict` in each `ollama.chat()` call | 512 (agent/voice), 256 (vision) | Without this cap, a small model can occasionally fail to emit a stop token and generate thousands of tokens in a runaway loop — this happened during testing and is why the cap exists. |
| Wake word | `WAKE_WORD_NAME` / `MODEL_PATH` in `wake_word.py` | `hey_jarvis_v0.1` | openwakeword ships a few other pretrained options (`alexa`, `hey_mycroft`, `weather`, `timer`). |
| Wake-word sensitivity | `THRESHOLD` in `wake_word.py` | `0.5` | Lower = more sensitive (more false triggers); higher = requires a clearer/louder "Hey Jarvis". |
| Stay-awake window | `STAY_AWAKE_MISSES` in `voice_agent.py` | `2` | How many consecutive empty listens before falling back to sleep (needing the wake word again). |

## Safety

- Shell commands and file writes require interactive confirmation (`y`/`N`) in the
  terminal before running — deliberately, since these can be destructive or hard to
  undo, and speech-to-text on a small model does occasionally mishear commands.
- Opening applications and URLs is auto-approved (low risk, reversible) — see
  `open_application`/`open_url` in `agent.py` if you want to add confirmation back.
- A small local model can misread intent or run away generating text — this project
  caps generation length (`num_predict`, see Tuning) and includes a repeat-action
  guard in the vision agent (hard-stops after 3 identical consecutive actions) as
  safety nets, not guarantees. Don't point this at anything you can't afford to have
  misused by a misheard voice command or a model's bad guess.
