import re

from lfx.custom import Component
from lfx.io import HandleInput, Output
from lfx.schema.message import Message

DISCLAIMER = "This is a screening tool, not a medical diagnosis."

COMMON_WORDS = set("""
a an the and or also as at by for from in is it its of on that this to with which
because since so due based are be been has have had was were will should
you your we our i me please kindly result results reason reasons
advised advice recommended recommend recommends suggest suggests important
""".split())

MUST_HAVE = {
    "R1": ["age"],
    "R2": ["bmi", "diabetes"],
    "R3": ["not physically active"],
    "R4": ["had diabetes during", "pregnancy"],
    "R5": ["bmi", "high blood pressure"],
    "R6": ["prediabetes range"],
    "R7": ["the diabetes range", "doctor"],
}


def _to_text(x):
    if x is None:
        return ""
    return getattr(x, "text", None) or str(x)


def get_line(text, name):
    for line in text.splitlines():
        line = line.lstrip("- ")
        if line.startswith(name + ":"):
            return line.split(":", 1)[1].strip()
    return ""


def get_words(text):
    return re.findall(r"[a-z]+|\d+", text.lower())


def clean(text):
    text = text.replace(DISCLAIMER, "")
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if len(lines) > 1 and lines[0].endswith(":"):
        lines = lines[1:]
    return " ".join(lines)


def find_problem(explanation, note, fired):
    if not explanation:
        return "empty answer"
    allowed = COMMON_WORDS | set(get_words(note))
    extra = [w for w in get_words(explanation) if w not in allowed]
    if extra:
        return "added words: " + ", ".join(sorted(set(extra)))
    t = " ".join(get_words(explanation))
    if len(re.findall(r"\b(not|no)\b", t)) != len(re.findall(r"\b(not|no)\b", note.lower())):
        return "changed a not or no"
    for rule in fired:
        for words in MUST_HAVE.get(rule, []):
            if words not in t:
                return f"{rule} is missing or changed"
    return ""


class ExplanationGuardrail(Component):
    display_name = "Explanation Guardrail"
    description = "Checks the LLM explanation against the fired rules before it is shown."
    icon = "shield-check"
    name = "ExplanationGuardrail"

    inputs = [
        HandleInput(name="summary", display_name="Summary",
                    input_types=["Message"], required=True),
        HandleInput(name="note", display_name="Reasons",
                    input_types=["Message"], required=True),
        HandleInput(name="explanation", display_name="LLM Explanation",
                    input_types=["Message"], required=True),
    ]
    outputs = [
        Output(display_name="Final Answer", name="final_answer",
               method="build_answer", types=["Message"]),
    ]

    def build_answer(self) -> Message:
        summary = _to_text(self.summary).strip()
        note = _to_text(self.note).strip()
        explanation = clean(_to_text(self.explanation))
        fired = get_line(summary, "Fired rules").split(", ")
        problem = find_problem(explanation, note, fired)
        if problem:
            title = "Explanation (from the rule engine)"
            explanation = note
            self.status = f"LLM explanation rejected: {problem}"
        else:
            title = "Explanation (from the LLM)"
            self.status = "LLM explanation accepted"
        text = (f"**Screening result**\n\n{summary}\n\n"
                f"**{title}**\n\n{explanation}\n\n{DISCLAIMER}")
        return Message(text=text)
