import json

from lfx.custom import Component
from lfx.io import HandleInput, Output
from lfx.schema.message import Message

REASONS = {
    "R1": "You have reached the age for routine screening.",
    "R2": "Your BMI is at or above the Asian cut-off of 23 and your parent or sibling has diabetes.",
    "R3": "You are not physically active.",
    "R4": "You had diabetes during a past pregnancy.",
    "R5": "Your BMI is at or above the Asian cut-off of 23 and you have high blood pressure.",
    "R6": "Your glucose test is in the prediabetes range.",
    "R7": "Your glucose test is in the diabetes range.",
}
ADVICE = {
    "See a doctor to confirm the glucose result": "Please see a doctor to confirm the glucose result.",
    "Diabetes screening and yearly testing recommended": "Diabetes screening and yearly testing are recommended.",
    "Diabetes screening recommended": "Diabetes screening is recommended.",
    "Keep a healthy lifestyle": "Please keep a healthy lifestyle.",
}


def _to_text(x):
    if x is None:
        return ""
    return getattr(x, "text", None) or str(x)


def get_line(text, name):
    for line in text.splitlines():
        if line.startswith(name + ":"):
            return line.split(":", 1)[1].strip()
    return "not available"


def show_score(value):
    return "not calculated" if value is None else value


def get_json(text):
    start = text.find("{")
    end = text.rfind("}")
    return json.loads(text[start:end + 1])


class ResultSummary(Component):
    display_name = "Result Summary"
    description = "Prints the rule, fuzzy and ML results without using the LLM."
    icon = "list-checks"
    name = "ResultSummary"

    inputs = [
        HandleInput(name="rule_result", display_name="Rule Result",
                    input_types=["Message"], required=True),
        HandleInput(name="fuzzy_result", display_name="Fuzzy Result",
                    input_types=["Message"], required=True),
        HandleInput(name="ml_result", display_name="ML Result",
                    input_types=["Message"], required=True),
    ]
    outputs = [
        Output(display_name="Summary", name="summary",
               method="build_summary", types=["Message"], group_outputs=True),
        Output(display_name="Reasons for LLM", name="reasons",
               method="build_reasons", types=["Message"], group_outputs=True),
    ]

    def build_summary(self) -> Message:
        rule = _to_text(self.rule_result)
        if not rule.strip():
            self.stop("summary")
            return Message(text="")
        fuzzy = get_json(_to_text(self.fuzzy_result))
        ml = get_json(_to_text(self.ml_result))

        lines = [
            f"- Mamdani Score: {show_score(fuzzy['mamdani_score'])}",
            f"- Sugeno Score: {show_score(fuzzy['sugeno_score'])}",
            f"- Priority: {fuzzy['priority']} ({fuzzy['confidence_level']})",
            f"- ML Probability: {ml['ml_prob']} ({ml['risk_category']})",
            f"- Fired rules: {get_line(rule, 'Fired rules')}",
            f"- Fuzzy rules: {', '.join(fuzzy['fired_rules']) or 'none'}",
            f"- Reasons: {get_line(rule, 'Reasons')}",
            f"- Final advice: {get_line(rule, 'Final advice')}",
            "",
            fuzzy["confidence_sentence"],
        ]
        if (ml["ml_pred"] == 1) != (fuzzy["priority"] == "High"):
            lines += ["", "The ML model gives a different result. "
                          "The rule engine and the fuzzy result take priority."]
        text = "\n".join(lines)
        self.status = text
        return Message(text=text)

    def build_reasons(self) -> Message:
        rule = _to_text(self.rule_result)
        if not rule.strip():
            self.stop("reasons")
            return Message(text="")
        fired = get_line(rule, "Fired rules").split(", ")
        advice = get_line(rule, "Final advice")
        sentences = [REASONS[r] for r in fired if r in REASONS]
        if not sentences:
            sentences = ["No risk reason was found from your answers."]
        sentences.append(ADVICE.get(advice, advice + "."))
        return Message(text=" ".join(sentences))
