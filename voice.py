import subprocess
import tempfile
import time

import soundfile as sf
from faster_whisper import WhisperModel

WHISPER_MODEL_SIZE = "medium"
PIPER_MODEL = "/home/kabi-dev/Documents/AI/agent/voices/en_US-amy-medium.onnx"

_whisper_model = None


def _get_whisper():
    global _whisper_model
    if _whisper_model is None:
        _whisper_model = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
    return _whisper_model


def record_and_transcribe(duration: int = 5, countdown: bool = True) -> str:
    if countdown:
        for i in range(3, 0, -1):
            print(f"Recording in {i}...")
            time.sleep(1)
        print(f"Listening for {duration}s — speak now!")

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        wav_path = f.name

    subprocess.run(
        ["arecord", "-D", "default", "-c", "1", "-r", "16000", "-f", "S16_LE", "-d", str(duration), wav_path],
        check=True,
        capture_output=True,
    )

    audio, sr = sf.read(wav_path, dtype="float32")
    model = _get_whisper()
    segments, info = model.transcribe(
        audio,
        language="en",
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        condition_on_previous_text=False,
    )
    segments = list(segments)
    # Reject very low-confidence segments (common for noise misheard as words)
    good_segments = [seg for seg in segments if seg.avg_logprob > -1.0 and seg.no_speech_prob < 0.6]
    text = " ".join(seg.text.strip() for seg in good_segments).strip()
    return text


def speak(text: str):
    piper_bin = "/home/kabi-dev/Documents/AI/agent/venv/bin/piper"
    result = subprocess.run(
        [piper_bin, "-m", PIPER_MODEL, "-f", "/tmp/claude-1000/s/695767336590/scratchpad/tts_out.wav"],
        input=text,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        print(f"[speak error] piper failed: {result.stderr}")
        return
    play_result = subprocess.run(
        ["aplay", "/tmp/claude-1000/s/695767336590/scratchpad/tts_out.wav"],
        capture_output=True,
        text=True,
    )
    if play_result.returncode != 0:
        print(f"[speak error] aplay failed: {play_result.stderr}")


if __name__ == "__main__":
    text = record_and_transcribe(duration=5)
    print(f"You said: {text!r}")
    speak(f"You said: {text}")
