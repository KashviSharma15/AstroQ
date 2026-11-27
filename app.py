"""AstroQ - AI-powered space science question generator (Flask + Groq)."""
import json
import math
import os
import random
import re

import requests
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template, request

load_dotenv()

app = Flask(__name__)

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "openai/gpt-oss-120b"

DIFFICULTY_GUIDE = {
    "Beginner": "simple recall and definitions for school students, e.g. 'What is a satellite?'",
    "Intermediate": "conceptual understanding of how things work, e.g. 'How does a geostationary "
                    "satellite maintain its position?'",
    "Advanced": "analysis and application with some physics, e.g. 'What factors influence orbital decay?'",
}
ALLOWED_COUNTS = (5, 10)
ALLOWED_TYPES = ("mcq", "short", "mixed")


class ApiError(Exception):
    def __init__(self, message, status=500):
        super().__init__(message)
        self.message = message
        self.status = status


# --------------------------------------------------------------------------
# Prompt building
# --------------------------------------------------------------------------
def build_messages(topic, difficulty, n_mcq, n_short, avoid):
    system = (
        "You are AstroQ, a careful question writer for space science education "
        "(astronomy, astrophysics, space exploration, missions, satellites, rockets, "
        "propulsion, space technology). You only write factually correct questions. "
        "If the requested topic is NOT related to space science, respond with exactly "
        '{"error": "off_topic"}. Otherwise respond with a single JSON object and nothing else.'
    )
    parts = [
        f"Topic: {topic}",
        f"Difficulty: {difficulty} - {DIFFICULTY_GUIDE[difficulty]}",
        f"Write exactly {n_mcq} multiple-choice question(s) and exactly {n_short} short-answer question(s).",
        "",
        "Return JSON in this exact shape:",
        '{"questions": [',
        '  {"type": "mcq", "question": "...", "options": ["...", "...", "...", "..."],',
        '   "answer_index": 0, "explanation": "1-2 sentences"},',
        '  {"type": "short", "question": "...", "answer": "1-2 sentence expected answer",',
        '   "explanation": "1-2 sentences"}',
        "]}",
        "",
        "Rules:",
        "- MCQs have exactly 4 distinct options, exactly one correct, answer_index is 0-3.",
        "- Do not put letters like 'A.' in front of options.",
        "- Questions must be different from each other and cover different aspects of the topic.",
        "- Keep every explanation short and factual.",
    ]
    if avoid:
        parts.append("- Do NOT repeat or closely rephrase these earlier questions:")
        parts.extend(f"  * {q}" for q in avoid)
    parts.append(f"(variation seed: {random.randint(1000, 9999)})")
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": "\n".join(parts)},
    ]


# --------------------------------------------------------------------------
# Groq API
# --------------------------------------------------------------------------
def call_groq(messages):
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key or api_key.startswith("paste_your"):
        raise ApiError("The server has no Groq API key yet. Add it to the .env file and restart.", 500)

    payload = {
        "model": os.getenv("GROQ_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL,
        "messages": messages,
        "temperature": 0.7,
        "max_tokens": 8000,
        "response_format": {"type": "json_object"},
    }
    if payload["model"].startswith("openai/gpt-oss"):
        payload["reasoning_effort"] = "low"  # keeps replies fast and leaves room for the quiz JSON
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    try:
        resp = requests.post(GROQ_URL, headers=headers, json=payload, timeout=60)
    except requests.Timeout:
        raise ApiError("The AI took too long to respond. Please try again.", 504)
    except requests.RequestException:
        raise ApiError("Could not reach the AI service. Check your internet connection.", 502)

    if resp.status_code != 200:
        app.logger.error("Groq error %s: %s", resp.status_code, resp.text[:500])

    if resp.status_code == 401:
        raise ApiError("The Groq API key was rejected. Check GROQ_API_KEY in .env.", 502)
    if resp.status_code == 429:
        raise ApiError("Groq rate limit reached. Wait a few seconds and try again.", 429)
    if resp.status_code == 404 or (resp.status_code == 400 and "model" in resp.text.lower()):
        raise ApiError("The AI model is unavailable. Set a valid GROQ_MODEL in .env.", 502)
    if resp.status_code != 200:
        # A 400 can also mean the model produced invalid JSON; the caller may retry.
        raise ApiError(f"The AI service returned an error ({resp.status_code}).", 502)

    try:
        return resp.json()["choices"][0]["message"]["content"]
    except (KeyError, IndexError, ValueError):
        raise ApiError("The AI returned an unexpected response.", 502)


# --------------------------------------------------------------------------
# Parsing + validation
# --------------------------------------------------------------------------
def clean_text(value):
    return re.sub(r"\s+", " ", str(value)).strip() if value is not None else ""


def strip_letter(option):
    return re.sub(r"^\(?[A-Da-d][\.\)]\s+", "", clean_text(option))


def parse_questions(raw):
    """Turn raw model text into a validated list of question dicts."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.MULTILINE).strip()
    try:
        data = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no JSON found")
        data = json.loads(text[start:end + 1])

    if isinstance(data, dict) and data.get("error") == "off_topic":
        raise ApiError(
            "AstroQ only covers space science. Try a topic like Black Holes, Mars Exploration "
            "or the James Webb Space Telescope.", 422)

    items = data.get("questions") if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("questions missing")

    cleaned = []
    for item in items:
        if not isinstance(item, dict):
            continue
        question = clean_text(item.get("question"))
        explanation = clean_text(item.get("explanation"))
        if not question:
            continue
        kind = clean_text(item.get("type")).lower()

        if kind == "mcq" or isinstance(item.get("options"), list):
            options = [strip_letter(o) for o in (item.get("options") or [])]
            if len(options) != 4 or len(set(o.lower() for o in options)) != 4 or not all(options):
                continue
            idx = item.get("answer_index")
            if isinstance(idx, str):
                idx = idx.strip()
                idx = "ABCD".find(idx.upper()) if idx.upper() in list("ABCD") else (
                    int(idx) if idx.isdigit() else None)
            if not isinstance(idx, int) or isinstance(idx, bool) or not 0 <= idx <= 3:
                continue
            correct = options[idx]
            random.shuffle(options)  # models tend to favour option A
            cleaned.append({
                "type": "mcq", "question": question, "options": options,
                "answer_index": options.index(correct), "explanation": explanation,
            })
        else:
            answer = clean_text(item.get("answer"))
            if not answer:
                continue
            cleaned.append({"type": "short", "question": question,
                            "answer": answer, "explanation": explanation})
    return cleaned


def generate_questions(topic, difficulty, count, qtype, avoid):
    if qtype == "mcq":
        n_mcq, n_short = count, 0
    elif qtype == "short":
        n_mcq, n_short = 0, count
    else:
        n_mcq = math.ceil(count / 2)
        n_short = count - n_mcq

    best = []
    for _ in range(2):  # one retry if the AI returns malformed output
        try:
            raw = call_groq(build_messages(topic, difficulty, n_mcq, n_short, avoid))
            questions = parse_questions(raw)
        except (ValueError, KeyError, TypeError):
            continue
        except ApiError as err:
            if err.status == 502 and "error (400)" in err.message:
                continue
            raise
        if len(questions) > len(best):
            best = questions
        if len(best) >= count:
            break

    if not best:
        raise ApiError("The AI gave an answer AstroQ could not read. Please try again.", 502)
    return best[:count]


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/generate", methods=["POST"])
def api_generate():
    body = request.get_json(silent=True) or {}
    topic = clean_text(body.get("topic"))
    difficulty = clean_text(body.get("difficulty"))
    qtype = clean_text(body.get("qtype")).lower()
    try:
        count = int(body.get("count"))
    except (TypeError, ValueError):
        count = 0

    if len(topic) < 2:
        return jsonify(error="Enter a space science topic first."), 400
    if len(topic) > 100:
        return jsonify(error="Keep the topic under 100 characters."), 400
    if difficulty not in DIFFICULTY_GUIDE:
        return jsonify(error="Choose a difficulty level."), 400
    if count not in ALLOWED_COUNTS:
        return jsonify(error="Choose 5 or 10 questions."), 400
    if qtype not in ALLOWED_TYPES:
        return jsonify(error="Choose a question type."), 400

    avoid = body.get("avoid") if isinstance(body.get("avoid"), list) else []
    avoid = [clean_text(q)[:200] for q in avoid[:20] if clean_text(q)]

    try:
        questions = generate_questions(topic, difficulty, count, qtype, avoid)
    except ApiError as err:
        return jsonify(error=err.message), err.status
    except Exception:  # last-resort guard so the app never crashes
        app.logger.exception("Unexpected error")
        return jsonify(error="Something went wrong on the server. Please try again."), 500

    return jsonify(topic=topic, difficulty=difficulty, qtype=qtype, questions=questions)


if __name__ == "__main__":
    app.run(debug=True, port=5000)
