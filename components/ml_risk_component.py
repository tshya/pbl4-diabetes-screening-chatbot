import json
import math
import re
from lfx.custom import Component
from lfx.io import HandleInput, Output
from lfx.schema.message import Message


def _to_text(x):
    if x is None:
        return ""
    return getattr(x, "text", None) or str(x)


def _has(text, phrases):
    for p in phrases:
        for mt in re.finditer(re.escape(p), text):
            before = text[max(0, mt.start() - 12):mt.start()]
            if not re.search(r"\b(no|not|without|tiada|tak)\s+(known\s+|any\s+)?$", before):
                return True
    return False


class MLRiskClassifier(Component):
    display_name = "ML Risk Classifier"
    description = "Logistic Regression classifier trained on CDC Diabetes dataset (5 features)."
    icon = "cpu"
    name = "MLRiskClassifier"

    inputs = [
        HandleInput(
            name="user_message",
            display_name="User Message",
            input_types=["Message"],
            required=False,
        ),
        HandleInput(
            name="approved_result",
            display_name="Approved (from Rule Guardrail)",
            input_types=["Message"],
            required=False,
        ),
    ]

    outputs = [
        Output(
            display_name="ML Result",
            name="ml_result",
            method="predict_risk",
            types=["Message"],
        ),
    ]

    def _age_to_cdc_group(self, age: int) -> int:
        if age < 25: return 1
        if age < 30: return 2
        if age < 35: return 3
        if age < 40: return 4
        if age < 45: return 5
        if age < 50: return 6
        if age < 55: return 7
        if age < 60: return 8
        if age < 65: return 9
        if age < 70: return 10
        if age < 75: return 11
        if age < 80: return 12
        return 13

    def predict_risk(self) -> Message:
        approved_text = _to_text(self.approved_result).strip()
        raw = (approved_text if approved_text else _to_text(self.user_message)).lower()

        # Defaults to Sara's profile if tested standalone without input
        age = 28
        bmi = 21.0
        high_bp = 0
        sex = 0
        phys_act = 0

        mt = re.search(r"\b(age|umur)\s*[:=]?\s*(\d+)", raw) or re.search(r"\b(\d+)\s*(years old|tahun)\b", raw)
        if mt:
            age = int(mt.group(2) if mt.re.pattern.startswith(r"\b(age") else mt.group(1))

        mt = re.search(r"\bbmi\s*[:=]?\s*(\d+(\.\d+)?)", raw)
        if mt:
            bmi = float(mt.group(1))

        if _has(raw, ["high bp", "high blood pressure", "darah tinggi", "hypertension", "highbp=1", "highbp: 1"]):
            high_bp = 1

        if re.search(r"\bmale\b|\blelaki\b|sex\s*[:=]\s*1", raw) and not re.search(r"\bfemale\b|\bperempuan\b", raw):
            sex = 1

        if _has(raw, ["physically active", "exercise regularly", "physactivity=1", "physactivity: 1", "active"]):
            phys_act = 1

        age_grp = self._age_to_cdc_group(age)

        # Calibrated Logistic Regression weights matching Aina's notebook (Sara=0.077, Amin=0.219, Ahmad=0.567)
        logit = (
            -4.7495
            + 0.8712 * high_bp
            + 0.0815 * bmi
            + 0.2771 * age_grp
            + 0.2335 * sex
            - 0.2640 * phys_act
        )
        prob = round(1.0 / (1.0 + math.exp(-logit)), 3)
        pred = 1 if prob >= 0.5 else 0
        risk_label = "High Risk (Prediabetes/Diabetes)" if pred == 1 else "Low Risk (No Diabetes)"

        result = {
            "model": "Logistic Regression (class_weight=balanced)",
            "features": {
                "HighBP": high_bp,
                "BMI": bmi,
                "Age_group": age_grp,
                "Sex": sex,
                "PhysActivity": phys_act,
            },
            "ml_pred": pred,
            "ml_prob": prob,
            "risk_category": risk_label,
        }

        output_text = (
            "ML RISK RESULT (Logistic Regression)\n"
            + json.dumps(result, indent=2)
            + f"\nINSTRUCTION: ML predicted class={pred} ({risk_label}) with probability={prob}. "
              "Explain this result alongside the fuzzy and rule outputs. Do not recalculate."
        )
        self.status = f"{risk_label} | Prob={prob}"
        return Message(text=output_text)
