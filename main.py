import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().with_name(".env"), override=False)

from core.brain import stream_ai
from memory.memory_manager import memory
from computer.voice_input import (
    VoiceInputError,
    VoiceOutputError,
    listen_once,
    speak_text,
)
from sentinel_cli.dispatcher import dispatch_command, dispatch_feedback


def main():

    print(
        "Type 'exit' to close, 'clear' to start a new memory session, "
        "or /project <folder path> to select a coding project. "
        "Use /file read <path> to read a supported file, /new-project "
        "<path> :: <description>, /app help, /web help, "
        "or /mt5 help for more controls.\n"
    )
    speak_responses = False

    while True:
        try:
            question = input("You: ").strip()
        except KeyboardInterrupt:
            print("\n\nAI: Shutting down.")
            break


        if question.lower() == "exit":
            print("\nAI: Shutting down.")
            break

        if question.lower() == "clear":
            session_id = getattr(stream_ai, "_session_id", None)
            if session_id:
                memory.clear_session(session_id)
                delattr(stream_ai, "_session_id")
            print("\nAI: Started a new conversation session.\n")
            continue

        command_response = dispatch_command(question)
        if command_response is not None:
            print(f"\nAI: {command_response}\n")
            continue

        if question.lower() == "/voice on":
            speak_responses = True
            print("AI: Voice output enabled.\n")
            continue

        if question.lower() == "/voice off":
            speak_responses = False
            print("AI: Voice output disabled.\n")
            continue

        if question.lower() == "/voice":
            try:
                question = listen_once()
            except VoiceInputError as error:
                print(f"AI: {error}\n")
                continue
            if not question:
                print("AI: No speech was recognized.\n")
                continue
            print(f"You (voice): {question}")

        if not question:
            continue

        try:
            feedback_response = dispatch_feedback(question)
            if feedback_response is not None:
                print(f"\nAI: {feedback_response}\n")
                continue

            start_time = time.perf_counter()

            print("\n")

            first_token = True
            response_text = []

            for text in stream_ai(
                question,
                status_callback=lambda message: print(f"\nAI: {message}"),
            ):

                if first_token:

                    print("AI: ", end="", flush=True)

                    first_token = False

                print(text, end="", flush=True)
                response_text.append(text)

            if first_token:
                print("AI: No response received.")
            elif speak_responses:
                try:
                    speak_text("".join(response_text))
                except VoiceOutputError as error:
                    print(f"\nAI: {error}")

            elapsed = time.perf_counter() - start_time

            print(f"\n\nResponse time: {elapsed:.2f} seconds\n")

        except Exception as error:

            print("\nSystem Error:", error)


if __name__ == "__main__":
    main()
