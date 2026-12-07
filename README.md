# AgentFlow

**AgentFlow** is an extensible multi-agent workflow platform. You describe a task (a job application, a research report, an interview prep session), and a team of specialized AI agents plans, executes, validates, and writes the final deliverable — streaming progress back to the browser in real time.

No LangChain. No CrewAI. No AutoGen. The orchestrator and every agent is written from scratch in ~2 000 lines of Python.

---

## Table of Contents

1. [How it works](#how-it-works)
2. [Architecture](#architecture)
3. [Run state machine](#run-state-machine)
4. [Built-in workflows](#built-in-workflows)
5. [Quick start (local)](#quick-start-local)
6. [Running with Docker](#running-with-docker)
7. [LLM provider presets](#llm-provider-presets)
8. [Adding a new agent](#adding-a-new-agent)
9. [Adding a new workflow](#adding-a-new-workflow)
10. [Tests](#tests)
11. [Benchmark](#benchmark)
12. [Screenshots](#screenshots)
13. [Benchmark results](#benchmark-results)
14. [Project structure](#project-structure)

---

## How it works

```
User submits a task
      │
      ▼
PlannerAgent   →  produces an ordered list of steps (JSON)
      │
      ▼
Human approval gate  (optional — controlled per workflow)
      │
      ▼
Orchestrator   →  fans out ready steps to ExecutorAgents
      │              each executor can call tools (web, PDF, search, calc…)
      ▼
ValidatorAgent →  checks every completed step against workflow rules
      │
      ▼
WriterAgent    →  assembles the validated results into a final document
      │
      ▼
SSE stream     →  every event (step started / tool call / token / done)
                   is pushed to the browser as it happens
```

Each agent runs an **autonomous tool-call loop**: it calls the LLM, inspects the response for a `tool_use` block, executes the matching tool, appends the result, and loops until the LLM produces a plain-text answer or hits the step cap.

All agent roles and workflow definitions live in YAML files under `backend/config/`. No code changes are needed to add a new workflow or tune an existing agent.

---

## Architecture

```mermaid
graph TD
    Browser["Browser (React 18 + Vite)"]
    Browser -->|REST / multipart| Routes
    Browser -->|SSE EventSource| Routes

    subgraph FastAPI
        Routes["Routes\n(health · workflows · tasks)"]
        Routes --> Orchestrator
        Orchestrator --> PlannerAgent
        Orchestrator --> ExecutorAgent
        Orchestrator --> ValidatorAgent
        Orchestrator --> WriterAgent
        Orchestrator --> ResearcherAgent
    end

    subgraph Agents
        PlannerAgent
        ExecutorAgent
        ValidatorAgent
        WriterAgent
        ResearcherAgent
    end

    subgraph Tools
        WebFetch["web.py\n(fetch_job_posting, fetch_page)"]
        Search["search.py\n(web_search)"]
        Resume["resume.py\n(parse_resume)"]
        Match["matching.py\n(keyword_match)"]
        Calc["calc.py\n(calculator)"]
    end

    ExecutorAgent --> Tools
    ResearcherAgent --> Tools

    subgraph LLM Layer
        LLMClient["llm/client.py\n(AsyncOpenAI + tenacity)"]
        LLMCache["llm/cache.py\n(memory + SQLite)"]
        LLMPricing["llm/pricing.py\n(cost estimates)"]
    end

    Agents --> LLMClient
    LLMClient --> LLMCache

    subgraph Persistence
        SQLite[(SQLite\nRuns · Steps · Events · Cache)]
    end

    Orchestrator --> SQLite
    LLMCache --> SQLite

    subgraph SSE Bus
        EventQueue["asyncio.Queue\nper run_id"]
    end

    Orchestrator --> EventQueue
    Agents --> EventQueue
    EventQueue -->|GET /tasks/{id}/events| Browser
```

---

## Run state machine

```mermaid
stateDiagram-v2
    [*] --> created : POST /api/tasks

    created --> planning : orchestrator starts PlannerAgent
    planning --> awaiting_approval : plan ready, workflow requires approval
    planning --> running : workflow skips approval gate

    awaiting_approval --> running : POST /api/tasks/{id}/approve
    awaiting_approval --> failed : user cancels or timeout

    running --> completed : all steps validated + writer done
    running --> partial : some steps failed, writer used partial results
    running --> failed : unrecoverable error or hard cap reached

    completed --> [*]
    partial --> [*]
    failed --> [*]
```

---

## Built-in workflows

| Workflow | `workflow_id` | Description |
|---|---|---|
| Job Application | `job_application` | Fetches job posting, parses résumé, scores keyword match, drafts cover letter + tailored résumé bullets |
| Research Report | `research_report` | Web-searches a topic, synthesises sources, writes a structured Markdown report |
| Interview Prep | `interview_prep` | Analyses role + résumé, generates likely questions and model answers |

---

## Quick start (local)

### Prerequisites

- Python 3.9+
- Node.js 18+
- An LLM API key (OpenAI, Groq, Gemini, or any OpenAI-compatible endpoint)

### 1 — Clone and configure

```bash
git clone https://github.com/your-org/agentflow.git
cd agentflow
cp .env.example backend/.env
# edit backend/.env and set your OPENAI_API_KEY (or equivalent)
```

### 2 — Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The API is now available at `http://localhost:8000`. Visit `http://localhost:8000/health` to confirm.

### 3 — Frontend

Open a second terminal:

```bash
cd frontend
npm install
npm run dev
```

The UI is now available at `http://localhost:5173`. The Vite dev server proxies `/api` to `localhost:8000`.

---

## Running with Docker

```bash
cp .env.example .env
# edit .env and set your API key
docker compose up --build
```

| Service | URL |
|---|---|
| Frontend (nginx) | http://localhost:3000 |
| Backend (uvicorn) | http://localhost:8000 |

Data (SQLite database) is persisted in the named volume `agentflow-data`.

To stop:

```bash
docker compose down
```

To wipe the database volume:

```bash
docker compose down -v
```

---

## LLM provider presets

Copy the relevant block into `backend/.env` (or the root `.env` when using Docker).

### OpenAI

```env
OPENAI_API_KEY=sk-...
LLM_MODEL=gpt-4o
LLM_BASE_URL=https://api.openai.com/v1
```

### Groq (fast, free tier available)

```env
OPENAI_API_KEY=gsk_...
LLM_MODEL=llama-3.3-70b-versatile
LLM_BASE_URL=https://api.groq.com/openai/v1
```

### Google Gemini via OpenRouter

```env
OPENAI_API_KEY=sk-or-...
LLM_MODEL=google/gemini-2.0-flash-001
LLM_BASE_URL=https://openrouter.ai/api/v1
```

### Any OpenAI-compatible endpoint (Ollama, vLLM, LM Studio…)

```env
OPENAI_API_KEY=not-used
LLM_MODEL=mistral:7b
LLM_BASE_URL=http://localhost:11434/v1
```

---

## Adding a new agent

Agents are defined in `backend/config/agents.yaml`. Each entry maps a role name to an LLM configuration and a system prompt.

```yaml
# backend/config/agents.yaml
roles:
  my_summariser:
    model: gpt-4o-mini          # overrides the default model for this role
    temperature: 0.3
    max_tokens: 2048
    system_prompt: |
      You are a concise summariser. Given a body of text, return a
      bullet-point summary with no more than 10 items.
      Respond in JSON: {"summary": ["...", "..."]}
```

Then register the Python class (only needed if the agent has custom methods beyond the base tool-call loop):

```python
# backend/app/agents/my_summariser.py
from .base import BaseAgent

class SummariserAgent(BaseAgent):
    pass   # inherits the full tool-call loop — no extra code required
```

Add it to the role→class map:

```python
# backend/app/agents/registry.py
from .my_summariser import SummariserAgent

_ROLE_CLASS_MAP = {
    ...
    "my_summariser": SummariserAgent,
}
```

---

## Adding a new workflow

Workflows are defined in `backend/config/workflows.yaml`.

```yaml
# backend/config/workflows.yaml
workflows:
  press_release:
    display_name: "Press Release Writer"
    description: "Drafts a press release from a product brief."
    require_approval: false
    input_fields:
      - name: product_name
        label: "Product name"
        type: text
        required: true
      - name: brief
        label: "Product brief (paste text or upload PDF)"
        type: textarea
        required: true
    plan_template: |
      You will receive a product brief. Create a plan with these steps:
      1. Extract key claims and differentiators from the brief.
      2. Research comparable announcements for tone reference.
      3. Draft the press release (headline, dateline, body, boilerplate).
      4. Validate for AP Style compliance.
    validator_rules:
      - "Must contain a dateline"
      - "Headline must be ≤ 110 characters"
```

Restart the backend — the new workflow appears in the UI automatically. No Python changes required.

---

## Tests

### Backend (pytest)

```bash
cd backend
pytest                              # all tests
pytest tests/test_tools.py -v       # tools only
pytest tests/test_orchestrator.py   # orchestrator + YAML loading
pytest tests/test_api.py            # API endpoints (mocked LLM)
```

Expected: **41 tests pass** in < 2 s.

### Frontend (Vitest)

```bash
cd frontend
npm test                            # watch mode
npm test -- --run                   # single run (CI)
```

Expected: **25 tests pass** across 5 test files.

---

## Benchmark

`scripts/benchmark.py` runs the same workflow payload in two modes — multi-agent (parallel step execution) vs. single-agent (sequential) — and writes a CSV report.

```bash
cd backend
# make sure the server is running in another terminal first
python scripts/benchmark.py --workflow research_report --runs 3
```

Output: `benchmark_results.csv` + a printed summary table.

Options:

| Flag | Default | Description |
|---|---|---|
| `--workflow` | `research_report` | Workflow ID to benchmark |
| `--runs` | `5` | Number of repetitions per mode |
| `--concurrency` | `3` | Parallel runs for multi-agent mode |
| `--base-url` | `http://localhost:8000` | Backend URL |
| `--out` | `benchmark_results.csv` | Output file |

---

## Screenshots

> _Screenshots will be added after the first production deployment._

| View | Description |
|---|---|
| New Task | Workflow picker + dynamic input form + résumé upload |
| Run (planning) | Live plan editor with drag-to-reorder steps |
| Run (executing) | Step timeline, agent cards, real-time token counter |
| Run (complete) | Tabbed result viewer with copy / download |
| History | Searchable run table with cost and duration columns |

---

## Benchmark results

> _Results will be added after baseline benchmarks are run._

| Workflow | Mode | p50 latency | p95 latency | Avg cost |
|---|---|---|---|---|
| research_report | multi-agent | — | — | — |
| research_report | single-agent | — | — | — |
| job_application | multi-agent | — | — | — |
| job_application | single-agent | — | — | — |

---

## Project structure

```
agentflow/
├── backend/
│   ├── app/
│   │   ├── main.py              FastAPI app, lifespan, crash recovery
│   │   ├── config.py            pydantic-settings, lru_cache
│   │   ├── schemas.py           Pydantic v2 request/response models
│   │   ├── db.py                SQLAlchemy 2.x async (Run/Step/Event ORM)
│   │   ├── registry.py          bootstrap(), WorkflowRegistry, AgentRegistry
│   │   ├── run_context.py       RunContext + StepRecord dataclasses
│   │   ├── orchestrator.py      State machine, _ready_steps, retry loop
│   │   ├── events.py            asyncio queue + SQLite SSE bus
│   │   ├── llm/
│   │   │   ├── client.py        AsyncOpenAI wrapper, tenacity retries
│   │   │   ├── cache.py         2-layer cache (memory + SQLite)
│   │   │   └── pricing.py       PRICE_TABLE, estimate_cost()
│   │   ├── agents/
│   │   │   ├── base.py          BaseAgent, tool-call loop, EventEmitter
│   │   │   ├── planner.py       PlannerAgent — JSON plan generation
│   │   │   ├── executor.py      ExecutorAgent — step execution
│   │   │   ├── validator.py     ValidatorAgent — verdict JSON
│   │   │   ├── writer.py        WriterAgent — final document assembly
│   │   │   ├── researcher.py    ResearcherAgent — config-driven
│   │   │   └── registry.py      role → class map
│   │   ├── tools/
│   │   │   ├── registry.py      @register decorator, auto JSON schema
│   │   │   ├── web.py           fetch_job_posting, fetch_page, SSRF guard
│   │   │   ├── resume.py        parse_resume (PDF + TXT)
│   │   │   ├── matching.py      keyword_match (pure Python)
│   │   │   ├── search.py        web_search (Tavily / DuckDuckGo)
│   │   │   ├── calc.py          calculator (AST-safe, no eval)
│   │   │   └── loader.py        load_all_tools() import trigger
│   │   └── routes/
│   │       ├── health.py        GET /health
│   │       ├── workflows.py     GET /api/workflows, GET /api/models
│   │       └── tasks.py         8 task routes + SSE generator
│   ├── config/
│   │   ├── agents.yaml          5 agent roles
│   │   └── workflows.yaml       3 built-in workflows
│   ├── scripts/
│   │   └── benchmark.py         multi vs single-agent CSV benchmark
│   ├── samples/                 5 sample JSON payloads
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── test_tools.py        22 tests
│   │   ├── test_schemas.py      5 tests
│   │   ├── test_orchestrator.py 14 tests
│   │   └── test_api.py          API endpoint tests
│   ├── requirements.txt
│   ├── pytest.ini
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── types/index.ts       TypeScript types (mirror backend schemas)
│   │   ├── api/client.ts        Typed fetch wrapper, ApiError
│   │   ├── store/index.ts       Zustand: darkMode, settings, toasts
│   │   ├── hooks/
│   │   │   ├── useRunEvents.ts  Native EventSource, auto-reconnect
│   │   │   └── useToast.ts
│   │   ├── utils/format.ts      formatDuration, formatCost, statusBg
│   │   ├── components/          11 reusable components
│   │   ├── pages/
│   │   │   ├── NewTaskPage.tsx
│   │   │   ├── RunPage.tsx
│   │   │   └── HistoryPage.tsx
│   │   └── test/                5 test files (25 tests)
│   ├── package.json
│   ├── vite.config.ts
│   ├── tsconfig.json
│   ├── tailwind.config.js
│   ├── nginx.conf
│   └── Dockerfile
├── .env.example
├── docker-compose.yml
├── .dockerignore
└── README.md                    ← you are here
```

---

## License

MIT © 2026 AgentFlow contributors
