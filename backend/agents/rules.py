import re

from backend.agents.schemas import Intent


def _intent(intent: str, risk: int = 0, screen: bool = False, memory: bool = False) -> Intent:
    return Intent(evidence="matched a rule", intent=intent, needs_screen=screen,
                  needs_memory=memory, risk=risk)


NO_WORDS = re.compile(r"^\W*$")     # only symbols or spaces

# If a message mentions anything destructive, skip the rules and let the model judge the risk.
DANGER = re.compile(r"\b(delete|erase|format|uninstall|wipe|remove all|shutdown|shut down)\b", re.I)

# Words that suggest the user wants CHERI to DO something. Without any of them, it is plain chat.
ACTION = re.compile(
    r"\b(open|launch|click|type|press|scroll|search|find|play|take|screenshot|remind|task|tasks|"
    r"note|notes|pause|resume|observe|observing|observation|watch|watching|delete|remove|save|"
    r"create|add|mark|show|close|run|install|stop|start|go to)\b", re.I)

RULES = [
    (re.compile(r"^\s*(pause|stop|resume)\b.*\b(observ\w*|watch\w*|screen)\b", re.I),
     lambda: _intent("observation_control", 1)),
    (re.compile(r"\b(is|are)\b.*\bobservation\b.*\b(on|off|active|running)\b", re.I),
     lambda: _intent("observation_control", 0)),
    (re.compile(r"^\s*(remind me|add (a )?task|create (a )?(\w+ priority )?task|mark .* done|what tasks)", re.I),
     lambda: _intent("task", 1)),
    (re.compile(r"^\s*(create|make|write|add|save|find|search)\b.*\bnotes?\b", re.I),
     lambda: _intent("note", 1)),
    (re.compile(r"^\s*(open|launch|go to|search (google|youtube|the web)|take (a |the )?screenshots?)\b|\bscreenshot\b", re.I),
     lambda: _intent("computer_use", 1, screen=True)),
    (re.compile(r"\b(did i|have i|was i doing)\b|\bsummari[sz]e my (learning|week|day)\b", re.I),
     lambda: _intent("memory_query", 0, memory=True)),
    (re.compile(r"```|\b(traceback|exception|syntax error|\w+error)\b|\bthis code\b|\bpytest\b|"
                r"\b(write|fix|debug|review|refactor|convert|implement)\b.*"
                r"\b(code|function|script|class|test|bug|bugs|loop|query|regex|program|main\.py|\.py)\b", re.I),
     lambda: _intent("coding", 0)),
]


def rule_route(text: str) -> Intent | None:
    if NO_WORDS.match(text):
        return _intent("other")
    if DANGER.search(text):
        return None
    for pattern, build in RULES:
        if pattern.search(text):
            return build()
    if not ACTION.search(text):          # no action words and no rule matched: plain chat
        return _intent("chat")
    return None                          # ambiguous: ask the model