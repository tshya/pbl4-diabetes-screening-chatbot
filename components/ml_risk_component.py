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
        if not approved_text:
            self.stop("ml_result")
            return Message(text="")

        raw = approved_text.lower()
        age, bmi, high_bp, sex, phys_act = 0, 0.0, 0, 0, 0

        mt = re.search(r"\b(age|umur)\s*[:=]?\s*(\d+)", raw) or re.search(r"\b(\d+)\s*(years old|tahun)\b", raw)
        if mt:
            age = int(mt.group(2) if mt.re.pattern.startswith(r"\b(age") else mt.group(1))

        mt = re.search(r"\bbmi\s*[:=]?\s*(\d+(\.\d+)?)", raw)
        if mt:
            bmi = float(mt.group(1))

        if _has(raw, ["high bp", "high blood pressure", "darah tinggi", "hypertension", "highbp=1", "highbp: 1"]):
            high_bp = 1

        if re.search(r"\b(gender|sex)\s*[:=]\s*(male|lelaki|1)\b", raw):
            sex = 1
        elif re.search(r"\b(gender|sex)\s*[:=]\s*(female|perempuan|0)\b", raw):
            sex = 0
        elif re.search(r"\bmale\b|\blelaki\b", raw):
            sex = 1

        if re.search(
            r"\b(inactive|not active|not regular|physactivity\s*[:=]\s*0|active\s*[:=]\s*(no|false|0))\b",
            raw,
        ):
            phys_act = 0
        elif re.search(
            r"\b(physactivity\s*[:=]\s*1|active\s*[:=]\s*(yes|true|1))\b",
            raw,
        ):
            phys_act = 1
        elif _has(raw, ["physically active", "exercise regularly"]):
            phys_act = 1
        else:
            phys_act = 0

        age_grp = self._age_to_cdc_group(age)

        # Weights from Aina's logreg_diabetes.joblib (standardised model converted to raw features)
        logit = (
            -4.780845
            + 1.114381 * high_bp
            + 0.092082 * round(bmi)
            + 0.182945 * age_grp
            + 0.202757 * sex
            - 0.401424 * phys_act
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
