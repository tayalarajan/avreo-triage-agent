# Avreo Triage Agent

## 1. Short project summary
A lightweight, explainable AI triage agent for Northwind Home Services inbound customer messages.

## 2. Reviewer summary
This project is intentionally designed as a controlled workflow. Category, priority, routing, and escalation are deterministic and rule-based. LLM usage is restricted to customer-facing draft replies.

## 3. Project overview
The agent processes inbound messages from `data/05_Inbound_Messages.json` and outputs structured triage decisions for each message:

- `category`
- `priority`
- `route_to`
- `needs_human_review`
- `draft_reply`
- `reasoning`

## 4. Design judgement
Core principle:

```text
Rules decide business-critical outcomes.
LLM drafts customer-facing language.
Validation checks the final result.
```

This keeps operational decisions auditable and predictable while still using AI where language quality matters.

## 5. Architecture
```text
Input JSON
  -> Signal extraction
  -> Classification
  -> Priority assignment
  -> Routing
  -> Human review check
  -> Reply generation
  -> Output validation
  -> JSON and benchmark outputs
```

## 6. Repository structure
```text
avreo-triage-agent/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── main.py
│   └── triage_agent/
│       ├── __init__.py
│       ├── app.py
│       ├── common/
│       │   ├── __init__.py
│       │   └── io_utils.py
│       ├── domain/
│       │   ├── __init__.py
│       │   ├── rules.py
│       │   └── schemas.py
│       ├── evaluation/
│       │   ├── __init__.py
│       │   └── benchmark.py
│       ├── llm/
│       │   ├── __init__.py
│       │   └── prompts.py
│       └── workflow/
│           ├── __init__.py
│           └── graph.py
├── data/
│   ├── 05_Inbound_Messages.json
│   └── 06_Benchmark.json
├── output/
│   ├── triage_results.json
│   ├── benchmark_comparison.csv
│   └── benchmark_summary.json
├── writeup/
│   └── assessment_notes.md
└── tests/
    └── test_rules.py
```

## 7. Why LangGraph
LangGraph models the triage pipeline as explicit stateful nodes (`extract_signals`, `classify_message`, `assign_priority`, `assign_route`, `check_human_review`, `generate_reply`, `validate_output`) without unnecessary multi-agent complexity.

## 8. Why rule-based decisions
The project treats these fields as operational controls:

- `category`
- `priority`
- `route_to`
- `needs_human_review`

Deterministic handling makes behaviour explainable, testable, and safer for production operations.

## 9. LLM mode and fallback mode
- **LLM mode**: if `OPENAI_API_KEY` is present, `ChatOpenAI` drafts replies.
- **Fallback mode**: if key is missing, deterministic templates are used.

Core triage decisions remain rule-based in both modes.

## 10. Environment variables
Create `.env` from `.env.example`:

```text
OPENAI_API_KEY=your_openai_api_key_here
OPENAI_MODEL=gpt-4o-mini
```

`OPENAI_API_KEY` is optional because fallback mode is supported.

## 11. Setup instructions
### macOS / Linux
```bash
git clone <repo-url>
cd avreo-triage-agent
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

### Windows PowerShell
```powershell
git clone <repo-url>
cd avreo-triage-agent
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

## 12. How to run the agent
```bash
python -m src.main
```

## 13. How to run tests
```bash
pytest
```

## 14. Output files generated
Running `python -m src.main` generates:

- `output/triage_results.json`
- `output/benchmark_comparison.csv`
- `output/benchmark_summary.json`
- `writeup/assessment_notes.md`

## 15. Benchmark comparison files
- `output/benchmark_comparison.csv`: per-message field comparison vs benchmark (`category`, `priority`, `route_to`, `needs_human_review`).
- `output/benchmark_summary.json`: strict accuracy, per-field accuracy, mismatch IDs, and per-record mismatch details.

## 16. Assessment write-up
The detailed evaluation write-up is available here:

[`writeup/assessment_notes.md`](writeup/assessment_notes.md)

It includes strict accuracy, per-field benchmark breakdown, benchmark disagreements, agent failure analysis, tone review, and source-document contradictions.

## 17. Data/privacy note
Do not commit `.env`, API keys, or `.venv`. Assignment documents may contain private assessment materials; use a private repository unless public sharing is explicitly allowed.

## 18. Assumptions and limitations
- Service-radius handling is rule-based, not full geospatial calculation.
- Non-English detection is heuristic-based.
- Tone validation is deterministic and conservative.
- The project prioritizes explainability over model autonomy.

## 19. Quick verification checklist
1. Create and activate virtual environment.
2. Install dependencies (`pip install -r requirements.txt`).
3. Run agent (`python -m src.main`).
4. Run tests (`pytest`).
5. Verify output files exist under `output/` and `writeup/`.
