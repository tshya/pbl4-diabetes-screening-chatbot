"""
Fuzzy Risk Component - PBL 3 (Group Hola World)
Chatbot Screening for Early Type 2 Diabetes Risk

Single file: fuzzy engine + Langflow custom component.
- Membership functions follow Aina's Table 1 (Item 1a).
- Rules FR1-FR10 follow Hardina's Table 1 (Item 2a).
- Mamdani (min-max, centroid) is the main score. Sugeno (zero-order) is shown too.
- Safeguard: diabetes-range glucose always means "see a doctor" (original R7).
- Fallback: if no fuzzy rule fires, original R9 is used (low ADA score -> Low).
"""
import json
import re
from lfx.custom import Component
from lfx.io import HandleInput, Output
from lfx.schema.message import Message

# ---------------------------------------------------------------
# 1. Membership functions
# ---------------------------------------------------------------


def trap(x, a, b, c, d):
    """Trapezoid (a, b, c, d). Triangle = trap(a, b, b, c). a==b or c==d = shoulder."""
    if x < a or x > d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if x < b:
        return (x - a) / (b - a)
    return (d - x) / (d - c)


def tri(x, a, b, c):
    return trap(x, a, b, b, c)


LIMITS = {"age": (18, 80), "bmi": (15, 40), "fbg": (70, 200),
          "hba1c": (4, 10), "ada": (0, 11)}


def clamp(v, key):
    lo, hi = LIMITS[key]
    return max(lo, min(hi, v))


def fuzzify(facts):
    """Return a dict of membership degrees for the inputs that are available."""
    m = {}
    if "age" in facts:
        x = clamp(facts["age"], "age")
        m["age_young"] = trap(x, 18, 18, 30, 40)
        m["age_middle"] = tri(x, 30, 45, 60)
        m["age_old"] = trap(x, 50, 60, 80, 80)
    if "bmi" in facts:
        x = clamp(facts["bmi"], "bmi")
        m["bmi_normal"] = trap(x, 15, 15, 21, 23)
        m["bmi_over"] = tri(x, 22, 25, 28)
        m["bmi_obese"] = trap(x, 26, 30, 40, 40)
    if "fbg" in facts:
        x = clamp(facts["fbg"], "fbg")
        m["fbg_normal"] = trap(x, 70, 70, 92, 102)
        m["fbg_pre"] = trap(x, 98, 106, 120, 128)
        m["fbg_diab"] = trap(x, 120, 130, 200, 200)
    if "hba1c" in facts:
        x = clamp(facts["hba1c"], "hba1c")
        m["hba_normal"] = trap(x, 4, 4, 5.3, 5.8)
        m["hba_pre"] = trap(x, 5.5, 5.8, 6.3, 6.7)
        m["hba_diab"] = trap(x, 6.2, 6.6, 10, 10)
    if "ada_score" in facts:
        x = clamp(facts["ada_score"], "ada")
        m["ada_low"] = trap(x, 0, 0, 3, 5)
        m["ada_high"] = trap(x, 3, 5, 11, 11)
    return m


OUT_MF = {
    "Low": lambda z: trap(z, 0, 0, 20, 40),
    "Moderate": lambda z: tri(z, 30, 50, 70),
    "High": lambda z: trap(z, 60, 80, 100, 100),
}
SUGENO_CONST = {"Low": 20.0, "Moderate": 50.0, "High": 80.0}

# ---------------------------------------------------------------
# 2. Rule base FR1-FR10 (AND = min, OR = max). Missing input -> 0.
# ---------------------------------------------------------------


def firing_strengths(facts, m):
    g = lambda k: m.get(k, 0.0)
    asian = 1.0 if facts.get("asian") else 0.0
    fh = 1.0 if facts.get("family_history") else 0.0
    hbp = 1.0 if facts.get("high_bp") else 0.0
    bmi_hi = max(g("bmi_over"), g("bmi_obese"))
    return {
        "FR1": (max(g("age_middle"), g("age_old")), "Moderate"),
        "FR2": (min(g("age_old"), g("bmi_obese")), "High"),
        "FR3": (min(asian, bmi_hi, fh), "High"),
        "FR4": (min(asian, bmi_hi, hbp), "High"),
        "FR5": (g("fbg_pre"), "Moderate"),
        "FR6": (g("hba_pre"), "Moderate"),
        "FR7": (g("fbg_diab"), "High"),
        "FR8": (g("hba_diab"), "High"),
        "FR9": (min(g("ada_low"), g("fbg_normal")), "Low"),
        "FR10": (g("ada_high"), "High"),
    }


# ---------------------------------------------------------------
# 3. Inference: Mamdani (centroid) and Sugeno (weighted average)
# ---------------------------------------------------------------


def mamdani_centroid(agg_strength, step=0.01):
    """agg_strength: {'Low': w, 'Moderate': w, 'High': w}. Numeric centroid on 0-100."""
    num = den = 0.0
    n = int(round(100 / step))
    for i in range(n + 1):
        z = i * step
        mu = 0.0
        for label, w in agg_strength.items():
            if w > 0:
                mu = max(mu, min(w, OUT_MF[label](z)))
        wt = 0.5 if i in (0, n) else 1.0
        num += wt * z * mu
        den += wt * mu
    return num / den if den > 0 else None


def sugeno_weighted_average(fired):
    sw = sum(w for w, _ in fired.values())
    swz = sum(w * SUGENO_CONST[lab] for w, lab in fired.values())
    return swz / sw if sw > 0 else None


def label_and_confidence(z):
    """Label = output term with the highest membership at the score (tie -> higher risk)."""
    mus = {k: f(z) for k, f in OUT_MF.items()}
    best = max(["Low", "Moderate", "High"], key=lambda k: (round(mus[k], 6), ["Low", "Moderate", "High"].index(k)))
    c = mus[best]
    if c >= 0.75:
        level = "high confidence"
    elif c >= 0.5:
        level = "moderate confidence"
    else:
        level = "borderline"
    return best, round(c, 3), level


def run_fuzzy(facts):
    m = fuzzify(facts)
    fs = firing_strengths(facts, m)
    fired = {k: v for k, v in fs.items() if v[0] > 0}

    agg = {"Low": 0.0, "Moderate": 0.0, "High": 0.0}
    for w, lab in fired.values():
        agg[lab] = max(agg[lab], w)

    fbg, hba = facts.get("fbg"), facts.get("hba1c")
    safeguard = (fbg is not None and fbg >= 126) or (hba is not None and hba >= 6.5)
    glucose_given = fbg is not None or hba is not None

    result = {
        "inputs": facts,
        "memberships": {k: round(v, 3) for k, v in m.items() if v > 0},
        "fired_rules": {k: {"strength": round(w, 3), "output": lab} for k, (w, lab) in fired.items()},
        "aggregated": {k: round(v, 3) for k, v in agg.items()},
        "safeguard_R7": safeguard,
        "glucose_provided": glucose_given,
    }

    if not fired:
        ada = facts.get("ada_score")
        if ada is not None and 0 <= ada <= 4:
            result.update(method="fallback R9", mamdani_score=None, sugeno_score=None,
                          priority="Low", confidence=None, confidence_level="rule-based fallback")
        else:
            result.update(method="none", mamdani_score=None, sugeno_score=None,
                          priority="Unknown", confidence=None, confidence_level="insufficient information")
    else:
        z = mamdani_centroid(agg)
        s = sugeno_weighted_average(fired)
        lab, conf, level = label_and_confidence(z)
        result.update(method="fuzzy", mamdani_score=round(z, 2), sugeno_score=round(s, 2),
                      priority=lab, confidence=conf, confidence_level=level)

    if safeguard:
        result["priority"] = "High"
        result["final_advice"] = "SEE A DOCTOR (diabetes-range glucose, original rule R7 overrides the fuzzy score)"
    else:
        result["final_advice"] = {"High": "Diabetes screening recommended",
                                  "Moderate": "Diabetes screening is advisable",
                                  "Low": "Healthy lifestyle; routine screening",
                                  "Unknown": "More information needed"}[result["priority"]]
    if not glucose_given:
        result["note"] = "No glucose result given: rules FR5-FR9 inactive, so certainty is limited."
    return result


# ---------------------------------------------------------------
# 4. Reading facts from the user message (same style as PBL 2 guardrail)
# ---------------------------------------------------------------


def _has(text, phrases):
    """True if a phrase appears and is not negated ('no family history')."""
    for p in phrases:
        for mt in re.finditer(re.escape(p), text):
            before = text[max(0, mt.start() - 12):mt.start()]
            if not re.search(r"\b(no|not|without|tiada|tak)\s+(known\s+|any\s+)?$", before):
                return True
    return False


def parse_user_facts(user_text):
    text = user_text.lower()
    f = {}
    mt = re.search(r"\b(age|umur)\s*[:=]?\s*(\d+)", text) or re.search(r"\b(\d+)\s*(years old|tahun)\b", text)
    if mt:
        f["age"] = int(mt.group(2) if mt.re.pattern.startswith(r"\b(age") else mt.group(1))
    mt = re.search(r"\bbmi\s*[:=]?\s*(\d+(\.\d+)?)", text)
    if mt:
        f["bmi"] = float(mt.group(1))
    mt = re.search(r"\b(fbg|fasting\s+glucose|gula\s+puasa)\s*[:=]?\s*(\d+(\.\d+)?)", text)
    if mt:
        v = float(mt.group(2))
        f["fbg"] = v * 18 if v < 30 else v
    mt = re.search(r"\bhba1c\s*[:=]?\s*(\d+(\.\d+)?)", text)
    if mt:
        f["hba1c"] = float(mt.group(1))
    mt = re.search(r"\b(ada score|skor ada|ada)\s*[:=]?\s*(\d+)", text)
    if mt:
        f["ada_score"] = int(mt.group(2))
    if _has(text, ["asian", "asia"]):
        f["asian"] = True
    if _has(text, ["family history", "sejarah keluarga"]):
        f["family_history"] = True
    if _has(text, ["high bp", "high blood pressure", "darah tinggi", "hypertension"]):
        f["high_bp"] = True
    return f


def format_result(res):
    p = res["priority"]
    lvl = res["confidence_level"]
    if res["safeguard_R7"]:
        conf_sentence = (
            f"The result is {p} ({lvl}), and because your glucose is in the "
            f"diabetes range, please see a doctor for confirmation."
        )
    elif lvl == "high confidence":
        conf_sentence = f"The result is {p} with high confidence."
    elif lvl == "moderate confidence":
        conf_sentence = f"The result is likely {p}. Please confirm with screening."
    elif lvl == "borderline":
        conf_sentence = f"The result is borderline {p}. Please confirm with a doctor's check."
    elif lvl == "rule-based fallback":
        conf_sentence = f"Based on the ADA risk score fallback, the result is {p}."
    else:
        conf_sentence = "There is insufficient information to determine your screening priority."

    res["confidence_sentence"] = conf_sentence
    return (
        "FUZZY RISK RESULT (Type-1 Mamdani centroid + Sugeno)\n"
        + json.dumps(res, indent=2, ensure_ascii=False)
        + f"\nINSTRUCTION: explain this result only. Do not recalculate. "
          f"Include this exact sentence in your answer: \"{conf_sentence}\" "
          f"This is a screening tool, not a diagnosis."
    )


# ---------------------------------------------------------------
# 5. Langflow custom component
# ---------------------------------------------------------------


def _to_text(x):
    if x is None:
        return ""
    return getattr(x, "text", None) or str(x)


class FuzzyRiskComponent(Component):
    display_name = "Fuzzy Risk Component"
    description = "Type-1 fuzzy screening priority (Mamdani centroid + Sugeno) for T2 diabetes risk."
    icon = "activity"
    name = "FuzzyRiskComponent"

    inputs = [
        HandleInput(name="user_message", display_name="User Message",
                    input_types=["Message"], required=True),
        HandleInput(name="approved_result", display_name="Approved (from Rule Guardrail)",
                    input_types=["Message"], required=False),
    ]
    outputs = [
        Output(display_name="Fuzzy Result", name="fuzzy_result",
               method="build_fuzzy_result", types=["Message"]),
    ]

    def build_fuzzy_result(self) -> Message:
        # Read the FACTS line from the Conversational Rule Guardrail's Approved output first;
        # fall back to user_message only if a single-turn message was passed directly.
        approved_text = _to_text(self.approved_result).strip()
        raw = approved_text if approved_text else _to_text(self.user_message)
        facts = parse_user_facts(raw)

        # Range check: the chatbot is for adults (age 18-120), ADA score 0-11
        age = facts.get("age")
        ada = facts.get("ada_score")
        if (age is not None and not 18 <= age <= 120) or (
            ada is not None and not 0 <= ada <= 11
        ):
            self.status = "Input out of range"
            return Message(
                text="FUZZY RISK RESULT: not available. The input is outside "
                "the accepted range (age 18-120, ADA score 0-11). "
                "Do not give any risk result."
            )

        res = run_fuzzy(facts)
        text = format_result(res)
        self.status = (
            f"{res['priority']} | Mamdani={res['mamdani_score']} "
            f"| Sugeno={res['sugeno_score']}"
        )
        return Message(text=text)