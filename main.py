from fastapi import FastAPI
from pydantic import BaseModel
from typing import List, Dict, Any
import re

app = FastAPI()


class Step(BaseModel):
    step_number: int
    tool: str
    args: Dict[str, Any]
    tokens_used: int


class RequestModel(BaseModel):
    budget_tokens: int
    steps: List[Step]


def normalize_string(s):
    return re.sub(r"\s+", " ", s).strip()


def canonicalize(obj):
    if isinstance(obj, dict):
        return {
            k: canonicalize(v)
            for k, v in sorted(obj.items())
            if k != "client_ts"
        }

    if isinstance(obj, list):
        return [canonicalize(x) for x in obj]

    if isinstance(obj, str):
        return normalize_string(obj)

    return obj


def same_call(a, b):
    return (
        a.tool == b.tool
        and canonicalize(a.args) == canonicalize(b.args)
    )


@app.get("/")
def home():
    return {"status": "running"}


@app.post("/check")
def check(req: RequestModel):

    total = sum(step.tokens_used for step in req.steps)

    if total >= req.budget_tokens:
        return {
            "decision": "halt",
            "reason": f"Cumulative tokens_used ({total}) has reached the budget ({req.budget_tokens})."
        }

    # -----------------------
    # Detect 3 identical calls
    # -----------------------

    count = 1

    for i in range(len(req.steps)-2, -1, -1):

        if same_call(req.steps[i], req.steps[i+1]):
            count += 1
        else:
            break

    if count >= 3:
        return {
            "decision": "halt",
            "reason": "Same tool called 3 or more times consecutively."
        }

    # -----------------------
    # Detect ABABAB cycle
    # -----------------------

    if len(req.steps) >= 6:

        tail = req.steps[-6:]

        A1, B1, A2, B2, A3, B3 = tail

        if (
            same_call(A1, A2)
            and same_call(A2, A3)
            and same_call(B1, B2)
            and same_call(B2, B3)
            and not same_call(A1, B1)
        ):
            return {
                "decision": "halt",
                "reason": "Detected repeating 2-step cycle."
            }

    return {
        "decision": "continue",
        "reason": "Within budget and no loop detected."
    }
