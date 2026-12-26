import subprocess

KEYCODES = {
    "esc": 1, "escape": 1,
    "1": 2, "2": 3, "3": 4, "4": 5, "5": 6, "6": 7, "7": 8, "8": 9, "9": 10, "0": 11,
    "minus": 12, "equal": 13, "backspace": 14, "tab": 15,
    "q": 16, "w": 17, "e": 18, "r": 19, "t": 20, "y": 21, "u": 22, "i": 23, "o": 24, "p": 25,
    "enter": 28, "return": 28,
    "ctrl": 29, "leftctrl": 29,
    "a": 30, "s": 31, "d": 32, "f": 33, "g": 34, "h": 35, "j": 36, "k": 37, "l": 38,
    "shift": 42, "leftshift": 42,
    "z": 44, "x": 45, "c": 46, "v": 47, "b": 48, "n": 49, "m": 50,
    "alt": 56, "leftalt": 56,
    "space": 57,
    "f1": 59, "f2": 60, "f3": 61, "f4": 62, "f5": 63, "f6": 64,
    "f7": 65, "f8": 66, "f9": 67, "f10": 68, "f11": 87, "f12": 88,
    "rightctrl": 97, "rightalt": 100,
    "home": 102, "up": 103, "pageup": 104,
    "left": 105, "right": 106, "end": 107, "down": 108, "pagedown": 109,
    "insert": 110, "delete": 111,
    "meta": 125, "super": 125, "leftmeta": 125, "rightmeta": 126,
}


def _resolve_sequence(key_combo: str) -> list[str]:
    """Translate 'ctrl+a' into ydotool key event args: press modifiers, press key, release all in reverse."""
    parts = [p.strip().lower() for p in key_combo.split("+")]
    codes = []
    for part in parts:
        if part not in KEYCODES:
            raise ValueError(f"Unknown key name: {part}")
        codes.append(KEYCODES[part])

    events = [f"{code}:1" for code in codes]
    events += [f"{code}:0" for code in reversed(codes)]
    return events


def click(x: int, y: int) -> str:
    subprocess.run(["ydotool", "mousemove", "-a", "-x", str(x), "-y", str(y)], check=True)
    subprocess.run(["ydotool", "click", "0xC0"], check=True)
    return f"Clicked at ({x}, {y})"


def type_text(text: str) -> str:
    subprocess.run(["ydotool", "type", text], check=True)
    return f"Typed: {text}"


def key_press(key_combo: str) -> str:
    """key_combo examples: 'enter', 'ctrl+a', 'alt+tab'."""
    events = _resolve_sequence(key_combo)
    subprocess.run(["ydotool", "key"] + events, check=True)
    return f"Pressed key: {key_combo}"
