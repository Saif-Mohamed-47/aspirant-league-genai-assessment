# Aspirant League — Generative AI Intern Technical Assessment

**Candidate:** Saif Mohamed Saad  
**Demo Video Folder:** [Google Drive Demonstration Videos](https://drive.google.com/drive/folders/1hXwq3jJoLjc4ngjbJlov1up1zpwt2lTv?usp=sharing)  
**Selected Technical Problems:**
1. **Problem Statement 2:** [Real-Time Audio Intelligence & Information Extraction Pipeline](./ps2-audio-intelligence/)
2. **Problem Statement 5:** [Intelligent Document Understanding & Structured Data Extraction System](./ps5-doc-extraction/)
3. **Mandatory Common Challenge:** [Think Like a GenAI Engineer](./common-challenge/THINK_LIKE_A_GENAI_ENGINEER.md)

## Verified Highlights
- **PS2 (Audio Intelligence):** `7/7` pytest passed; 122s benchmark audio processed in **44.36s total** (`10.83s` ASR via `faster-whisper` + `33.38s` LLM extraction), beating the `< 60s` target while flagging noisy/unclear segments, abstaining on silence, and rejecting corrupted uploads (`HTTP 415`).
- **PS5 (Document Extraction):** `7/7` pytest passed; **97.78% field-level accuracy** (`88/90` fields) across 10 varied invoices including scanned image OCR fallback (`9/9` on scanned PDF), arithmetic mismatch detection, missing/not-found differentiation, and invalid PDF rejection (`HTTP 415`/`422`).

---

## Repository Structure
```text
aspirant-league-assessment/
├── README.md
├── .env.example
├── common-challenge/
│   └── THINK_LIKE_A_GENAI_ENGINEER.md
├── ps2-audio-intelligence/
│   ├── app/                      # FastAPI service, validation, faster-whisper ASR, chunked extractor
│   ├── scripts/                  # Audio sample generator & latency benchmark runner
│   ├── tests/                    # Automated unit & integration tests
│   ├── ARCHITECTURE.md
│   ├── TECHNICAL_DECISIONS.md
│   └── PERFORMANCE_REPORT.md
└── ps5-doc-extraction/
    ├── app/                      # FastAPI service, PDF ingestion + scanned OCR fallback, Pydantic grounding
    ├── scripts/                  # 12-sample PDF generator & 10-doc evaluation harness
    ├── tests/                    # Automated unit & integration tests
    ├── ARCHITECTURE.md
    ├── TECHNICAL_DECISIONS.md
    └── EVALUATION_REPORT.md
```

---

## Setup & Execution
1. Create a Python 3.12 virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r ps2-audio-intelligence/requirements.txt -r ps5-doc-extraction/requirements.txt
   ```
2. Copy `.env.example` to `.env` and configure `GEMINI_API_KEY` (and optionally local Ollama fallback `qwen2.5:7b`).
3. Run **PS2** on port `8001`:
   ```bash
   cd ps2-audio-intelligence
   python scripts/generate_samples.py
   python scripts/run_benchmark.py
   pytest -v
   uvicorn app.main:app --port 8001
   ```
4. Run **PS5** on port `8002`:
   ```bash
   cd ps5-doc-extraction
   python scripts/generate_samples.py
   python scripts/run_evaluation.py
   pytest -v
   uvicorn app.main:app --port 8002
   ```

---

## AI Tool Disclosure
In accordance with the assessment submission requirements, AI coding assistants were used responsibly during development:
- **AI Assistant Used:** Antigravity (Google DeepMind agentic coding assistant powered by Gemini).
- **How It Was Used:**
  - Assisted with scaffolding modular FastAPI project structures, Pydantic data schemas, and pytest test cases for edge/failure conditions.
  - Assisted in drafting Mermaid architecture diagrams, generating synthetic test invoice PDFs and audio test fixtures, and formatting evaluation reports.
  - All architectural decisions, validation rules (quote grounding, arithmetic cross-checks, silence abstention, latency instrumentation), benchmark runs, and final code reviews were verified and executed locally.
