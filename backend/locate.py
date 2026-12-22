"""Find a named button or menu with Windows UI Automation."""
import sys, time

from pywinauto import Desktop

from backend.control import BLOCKED, process_name, windows


def find(window, target: str):
    want = target.lower()
    for _ in range(4):  # the control list can be empty on the first try
        items = [(e, e.window_text().lower()) for e in window.descendants()
                 if e.window_text() and e.is_visible()]
        for test in (str.__eq__, str.startswith, str.__contains__):
            for element, name in items:
                if test(name, want):
                    return element
        time.sleep(0.5)
    return None


def main(app: str, target: str) -> str:
    hwnd = next((h for h, t in windows().items() if app.lower() in t), None)
    if hwnd is None:
        return f"I don't see a window for '{app}'."
    if process_name(hwnd) in BLOCKED:
        return "Blocked: I don't click in terminals or code editors."
    window = Desktop(backend="uia").window(handle=hwnd).wrapper_object()
    window.set_focus()
    element = find(window, target)
    if element is None:
        return f"I couldn't find '{target}' in {app}."
    element.click_input()
    return f"Clicked '{element.window_text()}' in {app}."


if __name__ == "__main__":
    print(main(sys.argv[1], sys.argv[2]))