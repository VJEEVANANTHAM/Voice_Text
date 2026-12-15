import io
import os
import sys
import wave
from pathlib import Path

import sounddevice as sd
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from backend.scenario import SCENARIO_GUIDANCE


MAX_RECORDING_SECONDS = 30
DEFAULT_MODEL = "gemini-3.5-flash-lite"

systemm_prompt = (
    '''
    i test engineer i have 10 years of experience in software testing and quality assurance.
    You are a helpful assistant that answers questions and fulfills requests based on the user's spoken input.
    
    '''
)

def record_audio():
    sample_rate = round(sd.query_devices(kind="input")["default_samplerate"])
    frames_left = sample_rate * MAX_RECORDING_SECONDS
    blocks = []

    def capture(indata, frames, _time_info, _status):
        nonlocal frames_left
        frame_count = min(frames, frames_left)
        blocks.append(bytes(indata[: frame_count * 2]))
        frames_left -= frame_count
        if frames_left == 0:
            raise sd.CallbackStop

    with sd.RawInputStream(
        samplerate=sample_rate, channels=1, dtype="int16", callback=capture
    ):
        input(f"Recording up to {MAX_RECORDING_SECONDS} seconds. Press Enter to send.\n")

    if not blocks:
        raise ValueError("No audio was captured. Try recording again.")

    audio = io.BytesIO()
    with wave.open(audio, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(b"".join(blocks))
    return audio.getvalue()


def stream_reply(client, model, audio):
    received_text = False
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=[
            types.Part.from_bytes(data=audio, mime_type="audio/wav"),
        ],
        config=types.GenerateContentConfig(
            system_instruction=systemm_prompt + "\n" + SCENARIO_GUIDANCE,
        ),
    ):
        text = chunk.text
        if text:
            print(text, end="", flush=True)
            received_text = True

    if received_text:
        print()
    else:
        print("Gemini returned no text.")


def main():
    load_dotenv(Path(__file__).with_name(".env"))
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("Set GEMINI_API_KEY in .env before running the app.", file=sys.stderr)
        return 1

    model = os.getenv("GEMINI_MODEL") or DEFAULT_MODEL
    try:
        input("Press Enter to start recording.\n")
        audio = record_audio()
        print("\nGemini reply\n", flush=True)
        with genai.Client(api_key=api_key) as client:
            stream_reply(client, model, audio)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        return 1
    except (sd.PortAudioError, ValueError) as exc:
        print(f"Could not process the recording: {exc}", file=sys.stderr)
        return 1
    except errors.APIError as exc:
        print(f"\nGemini request failed (status {exc.code}).", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"\nCould not connect to Gemini: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
