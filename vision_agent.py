import asyncio
import json
import re

import ollama

from screen import take_screenshot
from input_control import click, type_text, key_press

VISION_MODEL = "qwen2.5vl:3b"

SYSTEM_PROMPT = """You are a desktop vision agent. You see a screenshot of the user's screen and must achieve the user's goal by responding with exactly one JSON action per turn.

Available actions:
- {"action": "click", "x": <int>, "y": <int>}
- {"action": "type_text", "text": "<string>"}
- {"action": "key_press", "key_combo": "<string>"}  (e.g. "enter", "ctrl+a", "alt+tab")
- {"action": "done", "summary": "<string>"}

Rules:
- Look carefully at the screenshot before deciding coordinates (top-left is 0,0).
- Respond with ONLY the JSON object, nothing else. No explanation, no markdown fences.
- Take one action per turn. You will see a new screenshot after each action.
- Before acting, check the "Recent actions so far" list. If the text the user asked for is ALREADY visible on the screen exactly as requested, the task is complete: call "done" immediately. Do not take any further action once the goal text is visible.
- Pressing "enter" after text has already been typed does NOT make progress toward most goals. Only press enter if the task explicitly requires submitting or creating a new line.
- Never repeat the exact same action you already took in the last 2 steps (see history). If you notice you are about to repeat yourself, call "done" instead and explain why in the summary.
"""

IMPLS = {
    "click": lambda args: click(args["x"], args["y"]),
    "type_text": lambda args: type_text(args["text"]),
    "key_press": lambda args: key_press(args["key_combo"]),
}


def confirm(prompt: str) -> bool:
    answer = input(f"{prompt} [y/N] ").strip().lower()
    return answer == "y"


def extract_json(text: str) -> dict:
    text = text.strip()
    # Strip markdown code fences if present
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise ValueError(f"No JSON object found in model output: {text!r}")
    return json.loads(match.group(0))


async def run_task(instruction: str, max_steps: int = 10):
    history: list[str] = []
    last_actions: list[dict] = []

    for step in range(max_steps):
        screenshot_path = await take_screenshot()
        print(f"\n[step {step + 1}] screenshot: {screenshot_path}")

        history_text = "\n".join(history[-5:]) if history else "(no actions yet)"
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"Goal: {instruction}\n\n"
                    f"Recent actions so far:\n{history_text}\n\n"
                    "Here is the CURRENT screen. Respond with your next action as JSON."
                ),
                "images": [screenshot_path],
            },
        ]

        response = ollama.chat(model=VISION_MODEL, messages=messages, options={"num_ctx": 8192, "num_predict": 256})
        raw = response["message"]["content"]

        try:
            action = extract_json(raw)
        except ValueError as e:
            print(f"[parse error] {e}")
            continue

        name = action.get("action")
        print(f"[model says] {action}")

        if name == "done":
            print(f"\n[DONE] {action.get('summary', '')}")
            return

        if len(last_actions) >= 2 and last_actions[-1] == action and last_actions[-2] == action:
            print(f"\n[STOPPED] Agent repeated the same action 3 times in a row: {action}")
            return
        last_actions.append(action)

        impl = IMPLS.get(name)
        if impl is None:
            result = f"Unknown action: {name}"
        else:
            if not confirm(f"Agent wants to perform: {action}"):
                result = "Action blocked by user."
            else:
                result = impl(action)
                print(f"[action result] {result}")

        history.append(f"Step {step + 1}: {action} -> {result}")

    print("\n[STOPPED] Max steps reached without completion.")


if __name__ == "__main__":
    print(f"Vision agent ready (model: {VISION_MODEL}).")
    instruction = input("What should the agent do on screen? ")
    asyncio.run(run_task(instruction))
