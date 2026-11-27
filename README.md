# AstroQ – AI-Powered Space Science Question Generator

Enter a space science topic, pick a difficulty, and AstroQ generates MCQs and short-answer questions with correct answers and short explanations using the Groq API.

**Stack:** Python, Flask, HTML, CSS, JavaScript, Groq API

## Features
- Topic dropdown or custom topic
- Beginner / Intermediate / Advanced difficulty
- 5 or 10 questions
- Multiple choice, short answer, or mixed
- Check answer / show answer with explanations
- Regenerate (avoids repeating earlier questions) and Reset
- Input validation and friendly handling of API errors and malformed AI output

## Setup
1. Get a free API key at https://console.groq.com/keys
2. Open `.env` and replace `paste_your_groq_api_key_here` with your key
3. Run:

```bash
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux
pip install -r requirements.txt
python app.py
```

4. Open http://127.0.0.1:5000

## Project structure
```
AstroQ/
├── app.py            Flask backend + Groq integration
├── templates/index.html
├── static/style.css
├── static/script.js
├── requirements.txt
├── .env              API key (never committed)
├── .gitignore
└── README.md
```

## Notes
- The API key stays on the backend in `.env` and is never sent to the browser.
- No database: questions live on the page until you reset or refresh.
- If Groq retires the default model, set `GROQ_MODEL` in `.env`.
- Questions are AI-generated; verify important facts with trusted sources.
