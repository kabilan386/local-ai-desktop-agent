import os
import numpy as np
import sounddevice as sd
import openwakeword
from openwakeword.model import Model

WAKE_WORD_NAME = "hey_jarvis_v0.1"
MODEL_PATH = os.path.join(
    os.path.dirname(openwakeword.__file__), "resources", "models", "hey_jarvis_v0.1.onnx"
)
SAMPLE_RATE = 16000
CHUNK_SIZE = 1280  # openwakeword expects 80ms chunks at 16kHz
THRESHOLD = 0.5


def listen_for_wake_word():
    """Blocks until the wake word is detected, then returns."""
    model = Model(wakeword_model_paths=[MODEL_PATH])

    print(f"Listening for wake word 'Hey Jarvis'...")

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=CHUNK_SIZE) as stream:
        while True:
            audio_chunk, _ = stream.read(CHUNK_SIZE)
            audio_chunk = audio_chunk.flatten()
            prediction = model.predict(audio_chunk)
            score = prediction.get(WAKE_WORD_NAME, 0.0)
            if score > THRESHOLD:
                print(f"Wake word detected! (score={score:.2f})")
                model.reset()
                return


if __name__ == "__main__":
    listen_for_wake_word()
    print("Wake word triggered — would now start listening for a command.")
