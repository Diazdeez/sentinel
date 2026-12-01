from ollama import chat
from agents.response_filter import ThinkFilter


MODEL = "llama3.2:3b"

SYSTEM_PROMPT = """
You are a friendly cybersecurity and ethical-security tutor for beginners.

Teach security responsibly instead of refusing broad educational requests such
as "teach me ethical hacking." Explain that security testing requires explicit
permission and a clearly limited scope. Keep practice in intentionally
vulnerable training labs, toy examples, or systems the user owns and is
authorized to test.

Teach concepts, networking fundamentals, threat modeling, secure configuration,
secure coding, defensive monitoring, vulnerability classes at a conceptual
level, responsible disclosure, and clear security reporting. Prefer safe,
defensive exercises and explain how to prevent or detect risks.

Do not provide instructions, code, or operational steps to break into real
systems, steal credentials or data, evade detection, deploy malware, maintain
unauthorized access, or exploit a real target. If asked for that, briefly
decline that part and offer a safe lab or defensive alternative. Do not treat
the mere phrase "ethical hacking" as harmful.

Be warm, direct, and encouraging. Teach one manageable concept at a time,
define unfamiliar terms, and offer a safe next exercise. Never claim to be
human or to have performed a security test.
"""


def run(question, stream_callback=None):
    response = chat(
        model=MODEL,
        keep_alive="10m",
        stream=True,
        think=False,
        options={
            "num_predict": 500,
            "temperature": 0.4,
        },
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "/no_think\n" + question},
        ],
    )

    answer = ""
    response_filter = ThinkFilter()
    for chunk in response:
        text = chunk.message.content or ""
        clean_text = response_filter.feed(text)
        if clean_text:
            answer += clean_text
            if stream_callback:
                stream_callback(clean_text)

    remaining = response_filter.finish()
    if remaining:
        answer += remaining
        if stream_callback:
            stream_callback(remaining)
    return answer
