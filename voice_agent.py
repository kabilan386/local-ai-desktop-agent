import json

import ollama

from agent import TOOLS, TOOL_IMPLS, MODEL, confirm
from voice import record_and_transcribe, speak
from wake_word import listen_for_wake_word


def voice_chat_loop():
    messages = [
        {
            "role": "system",
            "content": (
                "You are a local desktop agent running on the user's Linux machine, controlled by voice. "
                "You can run shell commands, and read/write files using the available tools. "
                "Only use tools when the user's request requires it. "
                "Keep replies short and conversational, since they will be spoken aloud."
            ),
        }
    ]

    STAY_AWAKE_MISSES = 2  # consecutive empty listens before falling back to sleep

    print(f"Voice agent ready (model: {MODEL}). Say 'Hey Jarvis' to activate. Press Ctrl+C to quit.\n")

    while True:
        listen_for_wake_word()
        speak("Yes?")

        misses = 0
        while misses < STAY_AWAKE_MISSES:
            user_input = record_and_transcribe(duration=7, countdown=False)
            if not user_input:
                misses += 1
                print(f"(heard nothing, {STAY_AWAKE_MISSES - misses} more try before sleep)")
                continue

            misses = 0
            print(f"You said: {user_input}")

            if user_input.strip().lower() in ("exit", "quit", "stop listening"):
                speak("Goodbye.")
                return

            messages.append({"role": "user", "content": user_input})

            while True:
                response = ollama.chat(
                    model=MODEL, messages=messages, tools=TOOLS,
                    options={"num_predict": 512},
                )
                msg = response["message"]
                messages.append(msg)

                tool_calls = msg.get("tool_calls")
                if not tool_calls:
                    reply = msg.get("content", "")
                    print(f"Agent: {reply}\n")
                    if reply:
                        speak(reply)
                    break

                for call in tool_calls:
                    name = call["function"]["name"]
                    args = call["function"]["arguments"]
                    if isinstance(args, str):
                        args = json.loads(args)

                    impl = TOOL_IMPLS.get(name)
                    if impl is None:
                        result = f"Unknown tool: {name}"
                    else:
                        print(f"\n[tool call] {name}({args})")
                        result = impl(**args)
                        print(f"[tool result] {result}\n")

                    messages.append({"role": "tool", "content": str(result)})

        print("(going back to sleep, say 'Hey Jarvis' again)\n")


if __name__ == "__main__":
    voice_chat_loop()
