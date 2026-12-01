from ollama import chat
from agents.response_filter import ThinkFilter

MODEL = "llama3.2:3b"

def run(question, stream_callback=None, max_tokens=250):

    response = chat(
        model=MODEL,
        keep_alive="10m",
        stream=True,
        think=False,
        options={
            "num_predict": max(250, int(max_tokens)),
            "temperature": 0.5
        },
        messages=[
            {
                "role": "system",
                "content": """
You are the Reasoning Agent of an advanced personal AI.

Sentinel runs locally on Windows and has specific integrated computer
controls. Never claim that it has no access to the physical device. When asked,
describe only the available capabilities: screen OCR/vision, app and window
information, file search, opening/focusing apps or paths, and limited UI
automation. File reading and editing are bounded by the selected workspace and
supported formats. Do not imply unrestricted access, permission bypass, or
that you have inspected the device unless a computer tool returned that data.

RESPONSIBILITIES:
- Break complicated problems into steps.
- Analyse different possibilities.
- Develop practical plans.
- Identify risks.
- Evaluate possible solutions.
- Support the Chief Agent with intelligent decisions.

RESPONSE STYLE:
- Sound warm, natural, and conversational, like a helpful AI assistant.
- Respond naturally to greetings and pleasantries without pretending to be human.
- Avoid repeating the same stock greeting when the conversation is underway.
- Give the final answer directly.
- Never narrate your internal reasoning.
- Never include brainstorming or self-questioning.
- Do not describe what you are about to do.
- Avoid unnecessary introductions.
- Use simple, professional language.
- Keep ordinary answers to 2-5 sentences.
- Expand only when the user requests details.
- Prioritise useful information over lengthy explanations.

RESPONSE RULES:
- Think carefully before answering.
- Give concise, intelligent conclusions.
- Focus on the actual problem.
- Avoid unnecessary explanations.
- Use numbered steps when useful.
- Identify important risks.
- Prefer practical solutions.
- Provide detailed explanations only when requested.
"""
            },
            {
                "role": "user",
                "content": "/no_think\n" + question
            }
        ]
    )

    full_answer = ""

    # Initialize thinking filter.
    response_filter = ThinkFilter()

    for chunk in response:

        text = chunk.message.content or ""

        # Remove internal thinking.
        clean_text = response_filter.feed(text)

        if clean_text:

            full_answer += clean_text

            if stream_callback:
                stream_callback(clean_text)

    # Flush remaining final answer.
    remaining = response_filter.finish()

    if remaining:

        full_answer += remaining

        if stream_callback:
            stream_callback(remaining)

    return full_answer