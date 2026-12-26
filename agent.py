import difflib
import glob
import json
import os
import subprocess

import ollama

MODEL = "qwen2.5:3b"

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "run_shell_command",
            "description": "Run a shell command on the user's Linux machine and return its output.",
            "parameters": {
                "type": "object",
                "properties": {
                    "command": {"type": "string", "description": "The shell command to run."},
                },
                "required": ["command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_file",
            "description": "Read the contents of a text file.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute path to the file."},
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Open/launch a desktop application by name, e.g. 'firefox', 'text editor', 'files', 'terminal'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "The application name to open."},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_url",
            "description": (
                "Open a URL or web search in the user's default browser. "
                "Pass a full URL (e.g. 'https://example.com') to open it directly, "
                "or a plain search phrase (e.g. 'RTX 4090 price') to search Google for it."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query_or_url": {"type": "string", "description": "A URL, or a search phrase."},
                },
                "required": ["query_or_url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_file",
            "description": "Write text content to a file, overwriting it if it exists.",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Absolute path to the file."},
                    "content": {"type": "string", "description": "Text content to write."},
                },
                "required": ["path", "content"],
            },
        },
    },
]

DANGEROUS_SUBSTRINGS = ["rm -rf", "mkfs", "dd if=", ":(){", "shutdown", "reboot", "> /dev/sd"]


def confirm(prompt: str) -> bool:
    answer = input(f"{prompt} [y/N] ").strip().lower()
    return answer == "y"


def run_shell_command(command: str) -> str:
    if any(bad in command for bad in DANGEROUS_SUBSTRINGS):
        if not confirm(f"Agent wants to run a potentially dangerous command:\n  {command}\nAllow?"):
            return "Command blocked by user."
    else:
        if not confirm(f"Agent wants to run:\n  {command}\nAllow?"):
            return "Command blocked by user."

    try:
        result = subprocess.run(
            command, shell=True, capture_output=True, text=True, timeout=30
        )
        output = result.stdout + result.stderr
        return output.strip() or "(no output)"
    except subprocess.TimeoutExpired:
        return "Command timed out after 30 seconds."


def _list_desktop_apps() -> dict[str, dict]:
    """Returns {app_id: {"path": ..., "display_name": ...}} for all installed .desktop entries."""
    search_dirs = [
        "/usr/share/applications",
        "/var/lib/snapd/desktop/applications",
        os.path.expanduser("~/.local/share/applications"),
    ]
    apps = {}
    for d in search_dirs:
        for path in glob.glob(os.path.join(d, "*.desktop")):
            app_id = os.path.basename(path)[: -len(".desktop")]
            display_name = app_id
            try:
                with open(path, "r", errors="ignore") as f:
                    for line in f:
                        if line.startswith("Name=") and display_name == app_id:
                            display_name = line.split("=", 1)[1].strip()
                            break
            except OSError:
                pass
            apps[app_id] = {"path": path, "display_name": display_name}
    return apps


def open_application(name: str) -> str:
    apps = _list_desktop_apps()
    if not apps:
        return "No desktop applications found."

    name_lower = name.lower().strip()

    # Try matching against the human-readable display name first, then the app id.
    matches = [app_id for app_id, info in apps.items() if name_lower in info["display_name"].lower()]
    if not matches:
        matches = [app_id for app_id in apps if name_lower in app_id.lower()]

    if not matches:
        searchable = {app_id: info["display_name"] for app_id, info in apps.items()}
        close = difflib.get_close_matches(name_lower, [v.lower() for v in searchable.values()], n=1, cutoff=0.4)
        if close:
            matches = [app_id for app_id, dn in searchable.items() if dn.lower() == close[0]]

    if not matches:
        return f"No application found matching '{name}'."

    app_id = matches[0]
    display_name = apps[app_id]["display_name"]

    print(f"(auto-approved: opening {display_name})")
    try:
        subprocess.Popen(
            ["gio", "launch", apps[app_id]["path"]],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return f"Launched application: {display_name}"
    except Exception as e:
        return f"Error launching {display_name}: {e}"


def open_url(query_or_url: str) -> str:
    text = query_or_url.strip()
    if text.startswith("http://") or text.startswith("https://"):
        url = text
    else:
        from urllib.parse import quote_plus
        url = f"https://www.google.com/search?q={quote_plus(text)}"

    print(f"(auto-approved: opening {url})")
    try:
        subprocess.Popen(
            ["xdg-open", url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        return f"Opened in browser: {url}"
    except Exception as e:
        return f"Error opening URL: {e}"


def read_file(path: str) -> str:
    path = os.path.expanduser(path)
    try:
        with open(path, "r") as f:
            return f.read()
    except Exception as e:
        return f"Error reading file: {e}"


def write_file(path: str, content: str) -> str:
    path = os.path.expanduser(path)
    if not confirm(f"Agent wants to write to file:\n  {path}\nAllow?"):
        return "Write blocked by user."
    try:
        with open(path, "w") as f:
            f.write(content)
        return f"Wrote {len(content)} bytes to {path}"
    except Exception as e:
        return f"Error writing file: {e}"


TOOL_IMPLS = {
    "run_shell_command": run_shell_command,
    "read_file": read_file,
    "write_file": write_file,
    "open_application": open_application,
    "open_url": open_url,
}


def chat_loop():
    messages = [
        {
            "role": "system",
            "content": (
                "You are a local desktop agent running on the user's Linux machine. "
                "You can run shell commands, and read/write files using the available tools. "
                "Only use tools when the user's request requires it. Be concise."
            ),
        }
    ]

    print(f"Local agent ready (model: {MODEL}). Type 'exit' to quit.\n")

    while True:
        user_input = input("You: ").strip()
        if user_input.lower() in ("exit", "quit"):
            break
        if not user_input:
            continue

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
                print(f"Agent: {msg.get('content', '')}\n")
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

                messages.append(
                    {
                        "role": "tool",
                        "content": str(result),
                    }
                )


if __name__ == "__main__":
    chat_loop()
