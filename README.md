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

### Prerequisites

- Linux with a desktop session (tested on Ubuntu + GNOME/Wayland)
- [Ollama](https://ollama.com) installed and running
- `ydotool` + `ydotoold` (for input automation), with your user in the `input` group
- `gio`, `xdg-open` (usually preinstalled on GNOME-based distros)

### Pull the models

```bash
ollama pull qwen2.5:3b
ollama pull qwen2.5vl:3b
```

### Python environment

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

### Voice model (Piper TTS)

Download a voice model into `voices/`, e.g.:

```bash
mkdir -p voices
curl -L -o voices/en_US-amy-medium.onnx \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx
curl -L -o voices/en_US-amy-medium.onnx.json \
  https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/amy/medium/en_US-amy-medium.onnx.json
```

Whisper and openwakeword models download automatically on first run.

## Usage

```bash
./venv/bin/python3 agent.py          # text chat + tools
./venv/bin/python3 vision_agent.py   # screen vision + control
./venv/bin/python3 voice_agent.py    # voice agent (say "Hey Jarvis")
```

## Autostart (systemd user service)

See `jarvis-voice-agent.service` for an example systemd user unit that runs
`voice_agent.py` in the background and starts it on login.

```bash
cp jarvis-voice-agent.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now jarvis-voice-agent.service
```

## Safety

- Shell commands and file writes require interactive confirmation (`y`/`N`) by
  default.
- Opening applications and URLs is auto-approved (low risk, reversible).
- A small local model can misread intent or run away generating text — this project
  caps generation length (`num_predict`) and includes a repeat-action guard in the
  vision agent as safety nets, not guarantees.
