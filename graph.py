import ast
import os
import re
from typing import TypedDict, List, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from langchain_groq import ChatGroq
from langgraph.graph import StateGraph, START, END

load_dotenv()

MAX_ITERATIONS = 2

# Deterministic LLM for structured code auditing
# Model is configurable via GROQ_MODEL; Groq retires models often, so check console.groq.com/docs/models
MODEL_NAME = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
llm = ChatGroq(model=MODEL_NAME, temperature=0)


# ---------- Pydantic schemas (strict structured outputs) ----------
class AuditDraft(BaseModel):
    bugs: List[str] = Field(description="Logic errors, edge cases, or runtime bugs found.")
    security_risks: List[str] = Field(description="Security vulnerabilities or leaked secrets.")
    suggested_patch: str = Field(description="Clean, corrected Python code snippet.")


class CritiqueVerdict(BaseModel):
    is_approved: bool = Field(description="True ONLY if the patch fixes all static flags and bugs cleanly.")
    critique_notes: str = Field(description="Specific missing fixes or syntax flaws if not approved.")


# ---------- Robust structured-output helper ----------
def invoke_structured(schema, prompt: str, retries: int = 2):
    """Call the LLM and force output into a Pydantic schema.

    Tries Groq's native JSON-schema mode first (most reliable on gpt-oss models),
    then falls back to function calling. Retries on transient failures such as
    'tool_use_failed' where the model answers in prose instead of calling the tool.
    """
    last_err: Exception | None = None
    for method in ("json_schema", "function_calling"):
        structured = llm.with_structured_output(schema, method=method)
        for _ in range(retries):
            try:
                return structured.invoke(prompt)
            except Exception as e:  # noqa: BLE001
                last_err = e
    if last_err is not None:
        raise last_err
    raise RuntimeError(f"invoke_structured did not execute (retries={retries}).")


# ---------- Graph state ----------
class AuditState(TypedDict):
    code: str
    requirements: str
    static_findings: List[str]
    draft_review: dict
    critique_notes: str
    is_approved: bool
    iteration: int


# ---------- Deterministic checks (shared by tool node and critic) ----------
SECRET_PATTERNS = [
    (r"(?i)(api_key|secret|password|token)\s*=\s*['\"][^'\"]+['\"]",
     "Hardcoded credential/secret detected."),
    (r"\b(eval|exec)\s*\(", "Dangerous dynamic execution (eval/exec) detected."),
]


def run_static_checks(code: str) -> List[str]:
    findings = []
    try:
        ast.parse(code)
    except SyntaxError as e:
        findings.append(f"SyntaxError at line {e.lineno}: {e.msg}")
    for pattern, msg in SECRET_PATTERNS:
        if re.search(pattern, code):
            findings.append(msg)
    return findings


# ---------- Node 1: static tool node ----------
def static_tool_node(state: AuditState) -> dict:
    return {
        "static_findings": run_static_checks(state["code"]),
        "iteration": 0,
    }


# ---------- Node 2: reviewer (generator) ----------
def reviewer_node(state: AuditState) -> dict:
    prior = state.get("critique_notes") or "None (first pass)."
    prompt = f"""You are a senior Python code reviewer and security auditor.

USER REQUIREMENTS:
{state['requirements']}

ORIGINAL CODE:
```python
{state['code']}
```

STATIC ANALYSIS FINDINGS (must all be resolved in your patch):
{state['static_findings'] or 'None'}

PRIOR CRITIC FEEDBACK (address this if present):
{prior}

List bugs and security risks, then provide a complete corrected Python snippet
that is syntactically valid, contains no hardcoded secrets, and no eval/exec."""
    draft: AuditDraft = invoke_structured(AuditDraft, prompt)
    return {"draft_review": draft.model_dump()}


# ---------- Node 3: critic (evaluator) ----------
def critic_node(state: AuditState) -> dict:
    patch = state["draft_review"].get("suggested_patch", "")
    iteration = state["iteration"] + 1

    # Deterministic gate first: patch must parse and pass the same static checks
    patch_findings = run_static_checks(patch)
    if patch_findings:
        return {
            "is_approved": False,
            "critique_notes": "Patch failed deterministic checks: " + "; ".join(patch_findings),
            "iteration": iteration,
        }

    prompt = f"""You are a strict code-review critic.

REQUIREMENTS:
{state['requirements']}

ORIGINAL STATIC FINDINGS:
{state['static_findings'] or 'None'}

PROPOSED PATCH:
```python
{patch}
```

Approve ONLY if the patch resolves every static finding and satisfies the requirements.
Otherwise explain precisely what is still missing."""
    verdict: CritiqueVerdict = invoke_structured(CritiqueVerdict, prompt)
    return {
        "is_approved": verdict.is_approved,
        "critique_notes": verdict.critique_notes,
        "iteration": iteration,
    }


# ---------- Conditional edge ----------
def should_continue(state: AuditState) -> Literal["reviewer_node", "__end__"]:
    if state["is_approved"] or state["iteration"] >= MAX_ITERATIONS:
        return END
    return "reviewer_node"


# ---------- Build graph ----------
builder = StateGraph(AuditState)
builder.add_node("static_tool_node", static_tool_node)
builder.add_node("reviewer_node", reviewer_node)
builder.add_node("critic_node", critic_node)

builder.add_edge(START, "static_tool_node")
builder.add_edge("static_tool_node", "reviewer_node")
builder.add_edge("reviewer_node", "critic_node")
builder.add_conditional_edges("critic_node", should_continue)

audit_graph = builder.compile()