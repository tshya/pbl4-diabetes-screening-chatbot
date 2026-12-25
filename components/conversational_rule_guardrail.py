import re

from lfx.custom import Component
from lfx.io import HandleInput, Output
from lfx.schema.message import Message

GREETING = ("Hi! I am a screening assistant for early type 2 diabetes risk. "
            "I will ask you a few short questions. ")

QUESTIONS = {
    "age": "How old are you?",
    "sex": "Are you male or female?",
    "gestational": "Have you ever had diabetes during pregnancy (gestational diabetes)? (yes/no)",
    "family_history": "Does your father, mother, brother or sister have diabetes? (yes/no)",
    "high_bp": "Have you ever been told you have high blood pressure? (yes/no)",
    "active": "Do you exercise regularly, for example 150 minutes a week? (yes/no)",
    "asian": "Are you of Asian ancestry? (yes/no)",
    "body": "What is your weight (kg) and height (cm)? For example: 70 kg, 165 cm",
    "glucose": ("Optional: do you know your latest fasting blood glucose or HbA1c? "
                "Please include the unit, for example 6.1 mmol/L, 110 mg/dL or HbA1c 6.6%. "
                "Type skip if you do not know."),
}
ORDER = ["age", "sex", "gestational", "family_history", "high_bp",
         "active", "asian", "body", "glucose"]

USER_TAGS = ("user",)
BOT_TAGS = ("ai", "machine", "assistant", "bot")


def is_question(text):
    t = (text or "").strip().lower()
    if not t or re.search(r"\b(check|screen|test|assess) (me|my)\b", t):
        return False
    return t.endswith("?") or bool(
        re.match(r"^(what|how|why|who|when|where|can|could|is|are|does|do)\b", t)
    )


def split_turns(history_text):
    turns = []
    for line in (history_text or "").splitlines():
        m = re.match(r"^\s*([A-Za-z]+)\s*:\s?(.*)$", line)
        if m and m.group(1).lower() in USER_TAGS + BOT_TAGS:
            role = "user" if m.group(1).lower() in USER_TAGS else "bot"
            turns.append([role, m.group(2)])
        elif turns:
            turns[-1][1] += "\n" + line
    return [(r, t.strip()) for r, t in turns]


def which_question(bot_text):
    for key, q in QUESTIONS.items():
        if q in bot_text:
            return key
    return None


def is_guideline_question(history_text, current_text):
    bot_turns = [t for r, t in split_turns(history_text) if r == "bot"]
    if bot_turns and which_question(bot_turns[-1]):
        return False
    return is_question(current_text)


NO_WORDS = r"\b(no|nope|not|don't|dont|never|tak|tidak|tiada|bukan|takde|x)\b"
YES_WORDS = r"\b(yes|ya|yeah|yep|yup|y|ada|pernah|betul|sure|have|has|do)\b"


def parse_yes_no(text):
    t = text.lower()
    if re.search(NO_WORDS, t):
        return False
    if re.search(YES_WORDS, t):
        return True
    return None


def parse_age(text):
    if is_question(text):
        return None, "I can only help with diabetes risk screening."
    m = re.search(r"\b\d{1,3}\b", text)
    if not m:
        return None, "Please type your age as a number."
    age = int(m.group())
    if age < 18 or age > 120:
        return None, "This screening is for adults. Age must be between 18 and 120."
    return age, None


def parse_sex(text):
    t = text.lower()
    if re.search(r"\b(female|perempuan|wanita|woman|f)\b", t):
        return "female"
    if re.search(r"\b(male|lelaki|man|m)\b", t):
        return "male"
    return None


def parse_body(text):
    t = text.lower().replace(",", " ")
    weight = height_m = None
    m = re.search(r"(\d+(?:\.\d+)?)\s*kg", t)
    if m:
        weight = float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*cm", t)
    if m:
        height_m = float(m.group(1)) / 100
    else:
        m = re.search(r"(\d(?:\.\d+)?)\s*m\b", t)
        if m:
            height_m = float(m.group(1))
    if weight is None or height_m is None:
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]
        for n in nums:
            if height_m is None and (1.0 <= n <= 2.5 or 100 <= n <= 250) and n != weight:
                height_m = n if n <= 2.5 else n / 100
            elif weight is None and 25 <= n <= 300:
                weight = n
    if weight is None or height_m is None:
        return None, "Please give your weight in kg and height in cm, for example 70 kg, 165 cm."
    bmi = round(weight / (height_m ** 2), 1)
    if bmi < 10 or bmi > 70:
        return None, "That weight and height do not look right. Please check them."
    return bmi, None


SKIP_WORDS = r"\b(skip|no|none|tak tahu|tidak tahu|tak pasti|don't know|dont know|not sure|unknown)\b"


def parse_glucose(text):
    t = text.lower()
    found = {}
    hba = re.search(r"hba1c\s*(?:of|=|:|is)?\s*(\d+(?:\.\d+)?)\s*%?|(\d+(?:\.\d+)?)\s*%", t)
    if hba:
        found["hba1c"] = float(hba.group(1) or hba.group(2))
    mmol = re.search(r"(\d+(?:\.\d+)?)\s*mmol", t)
    if mmol:
        found["fbg"] = round(float(mmol.group(1)) * 18, 1)
    mg = re.search(r"(\d+(?:\.\d+)?)\s*mg", t)
    if mg:
        found["fbg"] = float(mg.group(1))
    fbg = re.search(r"\b(?:fbg|fasting(?: blood)? glucose|gula puasa)\s*(?:of|=|:|is)?\s*(\d+(?:\.\d+)?)", t)
    if fbg and "fbg" not in found:
        v = float(fbg.group(1))
        found["fbg"] = round(v * 18, 1) if v < 30 else v
    if not found:
        bare = re.findall(r"\d+(?:\.\d+)?", t)
        if bare and all(float(b) >= 40 for b in bare):
            found["fbg"] = float(bare[0])
        elif bare:
            return None, ("Is that fasting glucose in mmol/L or HbA1c in %? "
                          "Please type the number again with its unit.")
        elif re.search(SKIP_WORDS, t):
            return {}, None
        else:
            return None, "Please type a value with its unit, or type skip."
    if "hba1c" in found and not 3 <= found["hba1c"] <= 20:
        return None, "HbA1c should be between 3% and 20%. Please check the value."
    if "fbg" in found and not 40 <= found["fbg"] <= 600:
        return None, "Fasting glucose should be between 40 and 600 mg/dL. Please check the value."
    return found, None


def parse_answer(key, text):
    if key == "age":
        return parse_age(text)
    if key == "sex":
        v = parse_sex(text)
        return v, None if v else "Please answer male or female."
    if key == "body":
        return parse_body(text)
    if key == "glucose":
        return parse_glucose(text)
    v = parse_yes_no(text)
    return v, None if v is not None else "Please answer yes or no."


def next_key(facts):
    for key in ORDER:
        if key == "gestational" and facts.get("sex") != "female":
            continue
        if key not in facts:
            return key
    return None


def collect(history_text, current_text):
    turns = split_turns(history_text)
    if turns and turns[-1][0] == "user" and turns[-1][1] == current_text.strip():
        turns = turns[:-1]
    turns.append(("user", current_text.strip()))

    facts, pending, error = {}, None, None
    for role, text in turns:
        if role == "bot":
            pending = which_question(text)
            continue
        if pending is None:
            continue
        value, err = parse_answer(pending, text)
        if value is not None:
            facts[pending] = value
            error = None
        else:
            error = err
        pending = None
    return facts, error


def ada_score(f):
    s = 0
    age = f["age"]
    s += 0 if age < 40 else 1 if age < 50 else 2 if age < 60 else 3
    s += 1 if f["sex"] == "male" else 0
    s += 1 if f.get("gestational") else 0
    s += 1 if f["family_history"] else 0
    s += 1 if f["high_bp"] else 0
    s += 1 if not f["active"] else 0
    bmi = f["body"]
    s += 0 if bmi < 25 else 1 if bmi < 30 else 2 if bmi < 40 else 3
    return s


def run_rules(f):
    age, bmi, asian = f["age"], f["body"], f["asian"]
    female = f["sex"] == "female"
    fbg = f["glucose"].get("fbg")
    hba = f["glucose"].get("hba1c")
    score = ada_score(f)

    fired, notes = [], []
    if age >= 35:
        fired.append("R1"); notes.append("routine screening age reached")
    if asian and bmi >= 23 and f["family_history"]:
        fired.append("R2"); notes.append("BMI at or above the Asian cut-off of 23 with a parent or sibling who has diabetes")
    if not f["active"]:
        fired.append("R3"); notes.append("not physically active")
    if female and f.get("gestational"):
        fired.append("R4"); notes.append("diabetes during pregnancy, regular testing advised")
    if asian and bmi >= 23 and f["high_bp"]:
        fired.append("R5"); notes.append("BMI at or above the Asian cut-off of 23 with raised blood pressure")

    pre = (fbg is not None and 100 <= fbg <= 125) or (hba is not None and 5.7 <= hba <= 6.4)
    diab = (fbg is not None and fbg >= 126) or (hba is not None and hba >= 6.5)
    if pre:
        fired.append("R6"); notes.append("glucose test in the prediabetes range")
    if diab:
        fired.append("R7"); notes.append("glucose test in the diabetes range")
    if pre:
        fired.append("R8"); notes.append("yearly testing advised")
    if score <= 4:
        fired.append("R9")
        risk = "low"
    else:
        fired.append("R10")
        risk = "high"

    if diab:
        category = "diabetes range"
        advice = "See a doctor to confirm the glucose result"
    elif pre:
        category = "prediabetes range"
        advice = "Diabetes screening and yearly testing recommended"
    else:
        category = "no glucose result" if fbg is None and hba is None else "normal range"
        if risk == "high" or any(r in fired for r in ("R1", "R2", "R4", "R5")):
            advice = "Diabetes screening recommended"
        else:
            advice = "Keep a healthy lifestyle"
    return score, risk, category, advice, fired, notes


def facts_line(f, score):
    parts = ["Asian" if f["asian"] else "not Asian",
             f"age {f['age']}", f"BMI {f['body']}"]
    if "fbg" in f["glucose"]:
        parts.append(f"fasting glucose {f['glucose']['fbg']} mg/dL")
    if "hba1c" in f["glucose"]:
        parts.append(f"HbA1c {f['glucose']['hba1c']}%")
    parts.append(f"ADA score {score}")
    parts.append("family history yes" if f["family_history"] else "no family history")
    parts.append("high blood pressure" if f["high_bp"] else "no high blood pressure")
    return ", ".join(parts)


def build_rule_result(f):
    score, risk, category, advice, fired, notes = run_rules(f)
    lines = [
        "FACTS: " + facts_line(f, score),
        "",
        "RULE ENGINE RESULT (PBL 2 rules R1-R10)",
        f"Sex: {f['sex']}. Physically active: {'yes' if f['active'] else 'no'}.",
        f"ADA Diabetes Risk Test score calculated by the system: {score} out of 11 ({risk} risk)",
        f"Glucose category: {category}",
        "Fired rules: " + ", ".join(fired),
        "Reasons: " + "; ".join(notes) if notes else "Reasons: none",
        f"Final advice: {advice}",
        "This is a screening result, not a diagnosis.",
    ]
    return "\n".join(lines)


def _to_text(x):
    if x is None:
        return ""
    if isinstance(x, list):
        return "\n".join(_to_text(i) for i in x)
    return getattr(x, "text", None) or str(x)


class ConversationalRuleGuardrail(Component):
    display_name = "Rule Guardrail (Conversational)"
    description = "Asks the screening questions one by one, then runs rules R1-R10."
    icon = "shield-check"
    name = "ConversationalRuleGuardrail"

    inputs = [
        HandleInput(name="user_message", display_name="User Message",
                    input_types=["Message"], required=True),
        HandleInput(name="chat_history", display_name="Chat History",
                    input_types=["Message"], required=False),
    ]
    outputs = [
        Output(display_name="Approved", name="approved",
               method="approved_output", types=["Message"]),
        Output(display_name="Ask Next Question", name="ask_next",
               method="ask_next_output", types=["Message"]),
        Output(display_name="Guideline Question", name="guideline_question",
               method="guideline_question_output", types=["Message"]),
    ]

    def _state(self):
        current = _to_text(self.user_message)
        history = _to_text(self.chat_history)
        facts, error = collect(history, current)
        return facts, error, next_key(facts), history, current

    def _stop(self, output_name):
        try:
            self.stop(output_name)
        except Exception:
            pass

    def approved_output(self) -> Message:
        facts, _, key, history, current = self._state()
        if is_guideline_question(history, current):
            self._stop("approved")
            return Message(text="")
        if key is not None:
            self._stop("approved")
            return Message(text="")
        text = build_rule_result(facts)
        self.status = text
        return Message(text=text)

    def ask_next_output(self) -> Message:
        facts, error, key, history, current = self._state()
        if is_guideline_question(history, current):
            self._stop("ask_next")
            return Message(text="")
        if key is None:
            self._stop("ask_next")
            return Message(text="")
        question = QUESTIONS[key]
        if error:
            text = f"Sorry. {error} {question}"
        elif not facts and not any(q in history for q in QUESTIONS.values()):
            text = GREETING + question
        else:
            text = question
        self.status = f"Waiting for: {key}"
        return Message(text=text)

    def guideline_question_output(self) -> Message:
        history = _to_text(self.chat_history)
        current = _to_text(self.user_message)
        if not is_guideline_question(history, current):
            self._stop("guideline_question")
            return Message(text="")
        self.status = "Guideline question"
        return Message(text=current)
