"""
Turn a job description or role brief into interview prompts with
model answers. Uses Gemini, then OpenAI, then a keyword heuristic
so the library still grows when no LLM key is configured.
"""

import json
import os
import re

from utils.feedback_generator import _extract_keywords

_PROMPT = """You write interview practice prompts for a speech-evaluation product.
Given the job brief below, produce exactly {count} distinct spoken-interview questions.
Each question must be answerable out loud in 60-120 seconds.

Return ONLY a JSON array. Each item:
{{
  "category": one of "Behavioral", "Technical/SWE", "Product/PM", "Academic Oral Exam", "Sales Pitch", "Public Speaking",
  "prompt": the question the candidate hears,
  "model_answer": a strong spoken answer (4-7 sentences) grounded in the brief,
  "key_concepts": 3 to 5 short phrases the answer should hit
}}

JOB BRIEF:
{brief}
"""

_CATEGORIES = (
    "Behavioral",
    "Technical/SWE",
    "Product/PM",
    "Public Speaking",
)


def _llm_text(prompt: str) -> str | None:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    if gemini_key and gemini_key != "YOUR_GEMINI_API_KEY":
        try:
            import google.generativeai as genai
            genai.configure(api_key=gemini_key)
            model = genai.GenerativeModel("gemini-1.5-flash")
            response = model.generate_content(prompt)
            if response and getattr(response, "text", None):
                return response.text
        except Exception as exc:
            print(f"Gemini question generation failed: {exc}")

    openai_key = os.getenv("OPENAI_API_KEY", "").strip()
    if openai_key and openai_key != "YOUR_OPENAI_API_KEY":
        try:
            from openai import OpenAI
            client = OpenAI(api_key=openai_key)
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.4,
                max_tokens=1800,
            )
            return response.choices[0].message.content
        except Exception as exc:
            print(f"OpenAI question generation failed: {exc}")
    return None


def _parse_items(raw: str) -> list[dict]:
    cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start == -1 or end == -1:
        return []
    data = json.loads(cleaned[start:end + 1])
    if not isinstance(data, list):
        return []
    items = []
    for entry in data:
        if not isinstance(entry, dict):
            continue
        prompt = str(entry.get("prompt", "")).strip()
        if len(prompt) < 12:
            continue
        concepts = entry.get("key_concepts") or []
        if isinstance(concepts, str):
            concepts = [c.strip() for c in concepts.split(",") if c.strip()]
        items.append({
            "category": str(entry.get("category") or "Behavioral")[:100],
            "prompt": prompt,
            "model_answer": str(entry.get("model_answer") or "").strip(),
            "key_concepts": [str(c).strip() for c in concepts if str(c).strip()][:6],
        })
    return items


def _fallback(brief: str, count: int) -> list[dict]:
    keywords = _extract_keywords(brief, top_n=max(count, 4)) or ["stakeholders", "priorities", "tradeoffs", "outcomes"]
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", brief.strip()) if len(s.strip()) > 30]
    anchor = sentences[0] if sentences else brief.strip()[:240]
    templates = [
        (
            "Behavioral",
            "Tell me about a time you had to handle {kw} when the stakes were high. What did you do, and what changed?",
            "Open with the situation, name the constraint around {kw}, describe the action you owned, and close with a measurable result. A strong answer ties the story back to this line from the role: {anchor}",
        ),
        (
            "Technical/SWE",
            "How would you approach {kw} in the first 30 days of this role? Walk through the steps out loud.",
            "Frame the problem, list the signals you would gather, name a concrete approach to {kw}, and say how you would know it worked. Ground the plan in: {anchor}",
        ),
        (
            "Product/PM",
            "A stakeholder disagrees with your plan for {kw}. How do you make the call and explain it?",
            "State the decision, the options you weighed, who is affected, and the tradeoff you accept. Connect it to the brief: {anchor}",
        ),
        (
            "Public Speaking",
            "In 90 seconds, pitch why you are the right person to own {kw} for this team.",
            "Lead with the outcome, give one proof point, name the risk you would watch, and end with a clear ask. Echo the role's emphasis: {anchor}",
        ),
    ]
    items = []
    for i in range(count):
        category, prompt_t, answer_t = templates[i % len(templates)]
        kw = keywords[i % len(keywords)]
        items.append({
            "category": category,
            "prompt": prompt_t.format(kw=kw),
            "model_answer": answer_t.format(kw=kw, anchor=anchor[:280]),
            "key_concepts": [kw, "tradeoff", "outcome", "next step"],
        })
    return items


def generate_questions_from_brief(brief: str, count: int = 4) -> dict:
    count = max(1, min(6, int(count)))
    brief = (brief or "").strip()
    source = "heuristic"
    items: list[dict] = []

    raw = _llm_text(_PROMPT.format(count=count, brief=brief[:6000]))
    if raw:
        try:
            items = _parse_items(raw)[:count]
            if items:
                source = "llm"
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            print(f"Question JSON parse failed: {exc}")

    if len(items) < count:
        items.extend(_fallback(brief, count - len(items)))

    return {"source": source, "questions": items[:count]}
