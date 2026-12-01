import importlib
import json
import os
import queue
import re
import time
from pathlib import Path


class VoiceInputError(RuntimeError):
    pass


class VoiceOutputError(RuntimeError):
    pass


WAKE_WORD_PATTERN = re.compile(
    r"\b(?:hey\s+)?sentinel\b",
    re.IGNORECASE,
)


def _extract_wake_word_command(text):
    match = WAKE_WORD_PATTERN.search(text)
    if match is None:
        return False, ""
    command = text[match.end():].strip(" \t\r\n,.;:!?-")
    return True, command


def listen_once(timeout=15):
    try:
        sounddevice = importlib.import_module("sounddevice")
        vosk = importlib.import_module("vosk")
    except (ImportError, OSError) as error:
        raise VoiceInputError(
            "Voice input dependencies are missing. Install requirements-voice.txt."
        ) from error

    project_root = Path(__file__).resolve().parent.parent
    model_path = Path(os.environ.get(
        "ADVANCEDAI_VOSK_MODEL_PATH",
        project_root / "models" / "vosk-model",
    ))
    if not model_path.is_dir():
        raise VoiceInputError(
            "Vosk model not found. Download a Vosk model and set "
            "ADVANCEDAI_VOSK_MODEL_PATH to its folder."
        )

    try:
        model = vosk.Model(str(model_path))
        recognizer = vosk.KaldiRecognizer(model, 16000)
    except (OSError, RuntimeError) as error:
        raise VoiceInputError(f"Could not load the Vosk model: {error}") from error

    audio_queue = queue.Queue()

    def on_audio(indata, frames, time_info, status):
        if status:
            audio_queue.put(status)
        audio_queue.put(bytes(indata))

    try:
        with sounddevice.RawInputStream(
            samplerate=16000,
            blocksize=8000,
            dtype="int16",
            channels=1,
            callback=on_audio,
        ):
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                try:
                    audio = audio_queue.get(timeout=0.25)
                except queue.Empty:
                    continue
                if not isinstance(audio, bytes):
                    continue
                if recognizer.AcceptWaveform(audio):
                    result = json.loads(recognizer.Result())
                    text = result.get("text", "").strip()
                    if text:
                        return text

            final_result = json.loads(recognizer.FinalResult())
            return final_result.get("text", "").strip()
    except (OSError, RuntimeError) as error:
        raise VoiceInputError(f"Could not access the microphone: {error}") from error


def listen_continuously(
    on_text,
    stop_event,
    status_callback=None,
    pause_event=None,
    wake_timeout=10,
):
    if not callable(on_text):
        raise ValueError("A transcript callback is required.")

    try:
        sounddevice = importlib.import_module("sounddevice")
        vosk = importlib.import_module("vosk")
    except (ImportError, OSError) as error:
        raise VoiceInputError(
            "Voice input dependencies are missing. Install requirements-voice.txt."
        ) from error

    project_root = Path(__file__).resolve().parent.parent
    model_path = Path(os.environ.get(
        "ADVANCEDAI_VOSK_MODEL_PATH",
        project_root / "models" / "vosk-model",
    ))
    if not model_path.is_dir():
        raise VoiceInputError(
            "Vosk model not found. Download an English Vosk model or set "
            "ADVANCEDAI_VOSK_MODEL_PATH to its folder."
        )

    try:
        model = vosk.Model(str(model_path))
        recognizer = vosk.KaldiRecognizer(model, 16000)
    except (OSError, RuntimeError) as error:
        raise VoiceInputError(f"Could not load the Vosk model: {error}") from error

    audio_queue = queue.Queue()
    armed_until = None
    was_paused = False

    def on_audio(indata, frames, time_info, status):
        audio_queue.put((bytes(indata), status))

    try:
        with sounddevice.RawInputStream(
            samplerate=16000,
            blocksize=8000,
            dtype="int16",
            channels=1,
            callback=on_audio,
        ):
            if status_callback:
                status_callback("Wake word active. Say 'Hey Sentinel' to speak.")
            while not stop_event.is_set():
                try:
                    audio, status = audio_queue.get(timeout=0.25)
                except queue.Empty:
                    if (
                        armed_until is not None
                        and time.monotonic() >= armed_until
                    ):
                        armed_until = None
                        if status_callback:
                            status_callback("Wake word timed out; say 'Hey Sentinel'.")
                    continue

                is_paused = pause_event is not None and pause_event.is_set()
                if is_paused:
                    if not was_paused:
                        recognizer.Reset()
                        armed_until = None
                    was_paused = True
                    continue
                if was_paused:
                    recognizer.Reset()
                    was_paused = False

                if status and status_callback:
                    status_callback(f"Microphone input notice: {status}")
                if not audio:
                    continue
                if recognizer.AcceptWaveform(audio):
                    result = json.loads(recognizer.Result())
                    text = result.get("text", "").strip()
                    if not text or stop_event.is_set():
                        continue

                    has_wake_word, command = _extract_wake_word_command(text)
                    if has_wake_word:
                        if command:
                            armed_until = None
                            on_text(command)
                        else:
                            armed_until = time.monotonic() + wake_timeout
                            if status_callback:
                                status_callback(
                                    "Wake word heard. Speak your command now."
                                )
                    elif (
                        armed_until is not None
                        and time.monotonic() < armed_until
                    ):
                        armed_until = None
                        on_text(text)
                    elif armed_until is not None:
                        armed_until = None
                        if status_callback:
                            status_callback("Wake word timed out; say 'Hey Sentinel'.")

    except (OSError, RuntimeError) as error:
        raise VoiceInputError(f"Could not access the microphone: {error}") from error


class SpeechOutput:
    def __init__(self):
        try:
            pyttsx3 = importlib.import_module("pyttsx3")
        except (ImportError, OSError) as error:
            raise VoiceOutputError(
                "Voice output dependencies are missing. Install requirements-voice.txt."
            ) from error

        try:
            self.engine = pyttsx3.init()
        except (OSError, RuntimeError) as error:
            raise VoiceOutputError(
                f"Could not initialize voice output: {error}"
            ) from error

    def speak(self, text):
        if not isinstance(text, str) or not text.strip():
            return
        try:
            self.engine.say(text)
            self.engine.runAndWait()
        except (OSError, RuntimeError) as error:
            raise VoiceOutputError(
                f"Could not speak the response: {error}"
            ) from error


def speak_text(text):
    if not isinstance(text, str) or not text.strip():
        return
    SpeechOutput().speak(text)
