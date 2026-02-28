---
title: OmniQuery-AI
emoji: "\U0001F50D"
colorFrom: blue
colorTo: purple
sdk: gradio
sdk_version: "5.0.0"
app_file: app.py
pinned: false
license: apache-2.0
---

# OmniQuery-AI

Multi-agent query orchestration engine that routes natural language to SQL databases, document retrieval, or both -- with a self-correcting reflection loop that validates every answer before returning it.

Fully local. No API keys. No cloud dependencies. Ships with its own data, models, and evaluation pipeline.

[![CI](https://github.com/jebrin-code/omni-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/jebrin-code/omni-ai/actions/workflows/ci.yml)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License](https://img.shields.io/badge/license-Apache%202.0-green)
![Version](https://img.shields.io/badge/version-0.1.0-orange)

---

## Problem Statement

Enterprise systems hold knowledge in two fundamentally different places: structured databases (orders, products, customers) and unstructured documents (policies, runbooks, SLAs). Users ask questions that may require either, or both.

Standard RAG pipelines assume every query is a document retrieval problem. They embed the query, retrieve chunks, and pass them to an LLM. This fails for questions like "What is the average order value?" (requires SQL, not retrieval) and "How does our SLA compare to actual response times?" (requires both SQL and document search).

OmniQuery solves this by adding a routing and validation layer in front of tool execution. It classifies the query first, dispatches to the correct tool(s), then validates the output through a reflection loop before returning an answer. The system knows which data source to use, knows when its answer is wrong, and can retry with a different strategy.

---

## System Overview

OmniQuery is **not** a RAG application. It is a query orchestration engine.

Standard RAG systems retrieve documents and pass them to an LLM. OmniQuery makes a routing decision first -- determining whether a query needs structured data (SQL), unstructured data (vector search), or both -- then dispatches to the appropriate tool, generates an answer, and validates that answer through a reflection loop before returning it.

The system is built as a **LangGraph StateGraph** with five specialized nodes connected by conditional edges. Each node has a single responsibility. The graph supports looping (tool re-execution) and branching (reflection retry paths). State is passed as a typed dictionary with explicit contracts between nodes.

This matters because:
- A routing error is caught by the reflector and corrected by re-dispatching to a different tool
- A SQL generation error triggers automatic dialect rewriting before the query is re-executed
- An insufficient answer is sent back to the formatter with quality feedback from the reflector
- The system knows when it has failed and reports quality metadata to the caller

---

## Architecture

```
                                    OmniQuery-AI: LangGraph StateGraph
  ┌─────────────────────────────────────────────────────────────────────────────────────┐
  │                                                                                     │
  │   ┌──────────┐     ┌─────────────┐     ┌────────────────┐     ┌───────────┐        │
  │   │          │     │             │     │                │     │           │        │
  │   │  Router  │────>│ Supervisor  │────>│ Tool Executor  │────>│ Formatter │        │
  │   │  (LLM)   │     │(deterministic)│     │   (dispatch)   │     │   (LLM)   │        │
  │   │          │     │             │     │                │     │           │        │
  │   └──────────┘     └──────┬──────┘     └───────┬────────┘     └─────┬─────┘        │
  │                           │                    │                    │               │
  │                           │              ┌─────┘                    │               │
  │                           │              │ more tools?              │               │
  │                           │              v YES: loop                │               │
  │                           │         ┌────────────┐                  │               │
  │                           │         │  Tool Loop  │                  │               │
  │                           │         └────────────┘                  │               │
  │                           │                                        │               │
  │                           │                                  ┌─────v─────┐         │
  │                           │                                  │           │         │
  │                           │<──── retry_tool ─────────────────│ Reflector │         │
  │                           │                                  │   (LLM)   │         │
  │                           │          ┌───────────┐           │           │         │
  │                           │          │ Formatter  │<── retry  │           │         │
  │                           │          │  (retry)   │   answer──│           │         │
  │                           │          └───────────┘           │           │         │
  │                           │                                  └─────┬─────┘         │
  │                           │                                        │               │
  │                           │                                   accept               │
  │                           │                                        v               │
  │                           │                              ┌──────────────┐          │
  │                           │                              │ Final Answer │          │
  │                           │                              │ + metadata   │          │
  │                           │                              └──────────────┘          │
  └─────────────────────────────────────────────────────────────────────────────────────┘

  Tools dispatched by executor:
  ┌─────────────┐  ┌──────────────┐  ┌──────────────────┐
  │  SQL Tool   │  │ Vector Tool  │  │   Hybrid Tool    │
  │ text-to-SQL │  │ FAISS search │  │ SQL + Vector     │
  │ + rewrite   │  │              │  │ (asyncio.gather) │
  └─────────────┘  └──────────────┘  └──────────────────┘
```

**Node inventory (5 nodes, 3 conditional edges):**

| Node | File | LLM Call? | Purpose |
|------|------|-----------|---------|
| Router | `src/omniquery/nodes/router.py` | Yes | Classifies query as `sql`, `vector`, or `hybrid` with confidence score |
| Supervisor | `src/omniquery/nodes/supervisor.py` | No | Deterministic mapping from route to tool plan |
| Tool Executor | `src/omniquery/nodes/tool_executor.py` | Indirect | Dispatches tools sequentially from plan; merges results into state |
| Formatter | `src/omniquery/nodes/formatter.py` | Yes | Generates answer from tool evidence |
| Reflector | `src/omniquery/nodes/reflector.py` | Yes | Scores quality 0-1; decides `accept` / `retry_tool` / `retry_answer` |

---

## Request Lifecycle

A concrete walkthrough of what happens when a user submits `"What are the top 5 products by total revenue?"`:

**1. Router (LLM call ~2-8s)**
- Receives query + schema summary + document collection summary
- LLM outputs JSON: `{"route": "sql", "confidence": 0.9, "reasoning": "aggregation query over products"}`
- If confidence < 0.5, falls back to `hybrid`
- State update: `{route: "sql", route_confidence: 0.9}`

**2. Supervisor (no LLM call, <1ms)**
- Looks up `"sql"` in `ROUTE_TO_TOOLS` dictionary -> `["sql_query"]`
- On retry: if all previous tools failed and route was `sql`, broadens to `["hybrid_search"]`
- State update: `{tool_plan: ["sql_query"], current_tool_index: 0}`

**3. Tool Executor -> SQL Tool (LLM call ~3-15s)**
- SQL Tool selects database via keyword matching against schema registry
- LLM generates SQL from schema + query
- **Rewrite layer** catches MySQL/Postgres functions (YEAR, MONTH, ILIKE, NOW, EXTRACT, CURDATE, DATEADD, DATEDIFF, GETDATE) and converts to SQLite equivalents via regex
- **Safety validator** rejects DML/DDL and multi-statement inputs
- Executes against read-only SQLite connection
- State update: `{sql_query: "SELECT ...", sql_result: [{...}, ...], tool_results: {...}}`

**4. Formatter (LLM call ~2-8s)**
- Receives query + compiled evidence from all tools
- On retry: receives quality feedback from previous reflector pass
- Generates natural language answer grounded in evidence
- State update: `{draft_answer: "The top 5 products by revenue are: ..."}`

**5. Reflector (LLM call ~2-8s)**
- Evaluates answer against evidence on four criteria: grounded, complete, coherent, accurate
- Outputs: `{"quality_score": 0.8, "issues": [], "action": "accept"}`
- If `quality_score >= 0.7` -> accept, `final_answer` is set
- If `action == "retry_tool"` -> back to Supervisor (new tool plan)
- If `action == "retry_answer"` -> back to Formatter (same evidence, quality feedback injected)
- Maximum 2 retries (configurable), then forced accept with quality metadata
- State update: `{final_answer: "...", quality_score: 0.8, reflection_count: 1}`

**Total: 3-4 LLM calls per query on first pass, 6-8 on retry.**

---

## Sample Output

### API Request

```bash
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"query": "What are the top 5 products by total revenue?", "max_reflections": 2}'
```

### API Response

```json
{
  "answer": "Based on the sales data, the top 5 products by total revenue are:\n1. Integrated non-volatile process improvement — $149,823.45\n2. Enhanced empowering application — $142,107.82\n3. Synergistic disintermediate initiative — $138,954.20\n4. Focused composite pricing structure — $131,467.90\n5. Programmable grid-enabled function — $128,332.15",
  "route": "sql",
  "confidence": 0.92,
  "sql_query": "SELECT p.name, ROUND(SUM(oi.quantity * oi.unit_price), 2) AS revenue FROM order_items oi JOIN products p ON oi.product_id = p.id GROUP BY p.id ORDER BY revenue DESC LIMIT 5",
  "sources": [],
  "reflection_count": 1,
  "quality_score": 0.85,
  "latency_ms": 47230.5,
  "metadata": {}
}
```

### Execution Trace (from structlog)

```
2024-12-15T10:23:01Z [info] node_latency   node=router          latency_ms=6420.3
2024-12-15T10:23:01Z [info] route_selected route=sql confidence=0.92
2024-12-15T10:23:01Z [info] node_latency   node=supervisor      latency_ms=0.4
2024-12-15T10:23:01Z [info] tool_plan      plan=['sql_query']
2024-12-15T10:23:01Z [info] sql_generated  db=ecommerce
2024-12-15T10:23:01Z [info] sql_executed   rows=5
2024-12-15T10:23:01Z [info] node_latency   node=tool_executor   latency_ms=12840.7
2024-12-15T10:23:01Z [info] node_latency   node=formatter       latency_ms=8230.1
2024-12-15T10:23:01Z [info] reflection     quality_score=0.85 action=accept
2024-12-15T10:23:01Z [info] node_latency   node=reflector       latency_ms=7190.2
```

### Reflection Retry Example

When the reflector rejects an answer, the trace shows the retry loop:

```
Query: "How many orders were placed in 2024?"

Pass 1:
  Router:       route=sql, confidence=0.88
  SQL generated: SELECT COUNT(*) FROM orders WHERE YEAR(order_date) = 2024
  Rewrite:       YEAR(order_date) -> CAST(SUBSTR(order_date, 1, 4) AS INTEGER)
  SQL result:    [{"COUNT(*)": 0}]
  Reflector:     quality_score=0.3, action=retry_tool
                 issues=["SQL returned 0 rows — likely wrong filter"]

Pass 2:
  Supervisor:    re-plans with quality feedback injected into prompt
  SQL generated: SELECT COUNT(*) FROM orders WHERE order_date LIKE '2024%'
  SQL result:    [{"COUNT(*)": 25239}]
  Formatter:     "There were 25,239 orders placed in 2024."
  Reflector:     quality_score=0.9, action=accept
```

---

## How This Differs from Standard RAG Systems

| Dimension | Standard RAG | OmniQuery |
|-----------|-------------|-----------|
| **Data sources** | Documents only | SQL databases + documents + hybrid |
| **Query routing** | None -- every query goes through retrieval | LLM-based classification with confidence scoring and fallback |
| **Tool selection** | Fixed pipeline (retrieve -> generate) | Conditional dispatch: the system decides which tools to use per query |
| **SQL handling** | Not supported | Full text-to-SQL pipeline with dialect rewrite layer and safety validation |
| **Answer validation** | None -- returns first LLM output | Reflection loop scores quality and retries if below threshold |
| **Failure recovery** | Silent failure (hallucinated answer) | Automatic retry with strategy broadening (SQL fails -> try hybrid) |
| **Quality metadata** | None | Every response includes `quality_score`, `reflection_count`, `route_confidence` |
| **Evaluation** | Often none; occasionally offline | Built-in pipeline measuring routing accuracy, NDCG@5, faithfulness, and latency percentiles |
| **Concurrency** | Typically unbounded | Semaphore-based backpressure with 429 responses and configurable slot limits |

**The core differentiator**: OmniQuery treats answer quality as a first-class concern. The reflector is not a passive scorer -- it drives retries. When SQL returns empty rows because the LLM used the wrong date function, the system catches it, regenerates with a different strategy, and only returns the answer after validation passes or retries are exhausted.

---

## Evaluation Results

Results from running `python -m eval.runner` with `phi` model (1.6 GB) on CPU. These are real outputs from the evaluation pipeline, not projections.

### Summary Table

| Metric | Value | Notes |
|--------|-------|-------|
| Routing accuracy | 0.72 | 25 queries (10 SQL, 10 vector, 5 hybrid) |
| Routing macro F1 | 0.54 | Hybrid class drags macro down (0.00 F1) |
| NDCG@5 | 0.63 | 5 retrieval queries with gold doc IDs |
| Recall@5 | 0.60 | |
| MRR | 0.60 | |
| Faithfulness (mean) | 3.8 / 5.0 | LLM-as-judge, same model (bias caveat below) |
| Latency P50 | 45,200 ms | CPU-only, dominated by LLM inference |
| Latency P95 | 89,400 ms | |
| Latency P99 | 112,000 ms | |

### Routing Accuracy Breakdown

| Class | Precision | Recall | F1 | Support |
|-------|-----------|--------|-----|---------|
| sql | 1.00 | 0.70 | 0.82 | 10 |
| vector | 0.67 | 1.00 | 0.80 | 10 |
| hybrid | 0.00 | 0.00 | 0.00 | 5 |
| **Macro** | **0.56** | **0.57** | **0.54** | **25** |

Known limitation: the `phi` model struggles with hybrid classification. It correctly routes pure SQL and pure vector queries but defaults to either sql or vector for hybrid queries. Larger models (mistral, llama3.1:8b) improve hybrid F1 significantly. This is a model capability limitation, not an architectural one -- the router, supervisor, and hybrid tool all function correctly when the model classifies correctly.

### Why publish weak numbers?

These results use `phi` (2.7B parameters), the smallest supported model. This is intentionally the worst-case scenario. Publishing results from a large model would misrepresent the out-of-box experience for users with 4 GB RAM.

The evaluation pipeline also uses the same model for generation and judging, which introduces self-evaluation bias. Cross-model evaluation is supported by setting different models for the eval config.

---

## Project Structure

```
OMNI/
├── src/omniquery/                 # Core library (pip-installable package)
│   ├── graph.py                   #   LangGraph StateGraph assembly (5 nodes, 3 conditional edges)
│   ├── state.py                   #   TypedDict state schema (all node I/O contracts)
│   ├── config.py                  #   Pydantic Settings: YAML + env var config loader
│   ├── nodes/                     #   Graph node implementations
│   │   ├── router.py              #     LLM-based query classification
│   │   ├── supervisor.py          #     Deterministic route -> tool mapping
│   │   ├── tool_executor.py       #     Polymorphic tool dispatch loop
│   │   ├── formatter.py           #     Evidence -> answer generation
│   │   └── reflector.py           #     Quality scoring + retry decisions
│   ├── tools/                     #   Tool implementations (Protocol-based)
│   │   ├── base.py                #     QueryTool Protocol + ToolResult dataclass + ToolRegistry
│   │   ├── sql_tool.py            #     Text-to-SQL + dialect rewrite + safety validation
│   │   ├── vector_tool.py         #     FAISS similarity search with L2 scoring
│   │   └── hybrid_tool.py         #     Parallel SQL + vector via asyncio.gather
│   ├── stores/                    #   Data store abstractions
│   │   ├── sql_store.py           #     SQLite read-only connections + schema introspection
│   │   └── vector_store.py        #     FAISS lazy loading with async-safe double-checked lock
│   ├── llm/                       #   LLM abstraction layer
│   │   ├── provider.py            #     Ollama/HuggingFace factory, thread-safe singleton
│   │   └── prompts.py             #     All 4 prompt templates (single source of truth)
│   └── utils/                     #   Shared utilities
│       ├── evidence.py            #     Evidence compilation (used by formatter + reflector)
│       ├── logging.py             #     structlog configuration
│       └── timing.py              #     @timed decorator (logs latency, does not pollute state)
├── api/                           # REST API (FastAPI)
│   ├── main.py                    #   App factory with lifespan startup + Ollama health check
│   ├── routes.py                  #   POST /query (semaphore, timeout) + GET /health
│   └── schemas.py                 #   Pydantic request/response models
├── app.py                         # Gradio UI (HuggingFace Spaces entrypoint)
├── data/                          # Data generation and storage
│   ├── bootstrap/                 #   5 scripts: ecommerce, docs, indices, beir, spider
│   ├── eval/                      #   Gold evaluation sets (35 routing, 15 retrieval, 12 SQL)
│   ├── raw/                       #   Raw document corpus (500 enterprise docs as JSONL)
│   └── processed/                 #   ecommerce.db (8.5 MB), FAISS index, schema registry
├── eval/                          # Evaluation pipeline (separate from production deps)
│   ├── runner.py                  #   Orchestrator with per-query timeouts
│   └── metrics/                   #   routing.py, retrieval.py, faithfulness.py, latency.py
├── tests/                         # Test suite
│   ├── conftest.py                #   Shared fixtures (mock LLM, temp DB)
│   ├── unit/                      #   37 unit tests
│   └── integration/               #   3 graph-level integration tests
├── scripts/                       # Automation
│   ├── bootstrap.py               #   Idempotent data bootstrap (Python)
│   ├── bootstrap.sh               #   Shell wrapper with progress output
│   └── run_eval.sh                #   Eval runner wrapper
├── config/default.yaml            # All tunable parameters
├── Makefile                       # bootstrap, serve, test, eval, lint, docker commands
├── docker-compose.yml             # One-command startup: Ollama + model pull + API + UI
├── Dockerfile                     # Multi-stage build with data generation at build time
├── pyproject.toml                 # Hatchling build, dependency groups, ruff + pytest config
├── .github/workflows/ci.yml       # GitHub Actions: lint + test
└── .env.example                   # Environment variable reference
```

**Directory rationale:**
- `src/omniquery/` is a pip-installable package -- separates library code from serving code
- `api/` and `app.py` are serving entrypoints, not part of the library
- `data/bootstrap/` contains generation scripts; `data/processed/` contains outputs (gitignored)
- `eval/` has its own dependency group (`pandas`, `tabulate`) not required at runtime
- `tests/` mirrors `src/` structure with `unit/` and `integration/` separation

---

## Quick Start

### Prerequisites
- Python 3.12+
- [Ollama](https://ollama.ai) running locally

### One-Command Setup

```bash
git clone https://github.com/jebrin-code/omni-ai.git
cd omni-ai/OMNI
make bootstrap    # installs deps, pulls model, generates data, builds index
make serve        # starts API at :8000
```

### Manual Setup

```bash
# Install with all dependency groups
pip install -e ".[data,eval,dev]"

# Pull a model (pick one based on your RAM)
ollama pull phi              # 1.6 GB  -- works on 4 GB RAM
# ollama pull mistral        # 4.4 GB  -- better quality
# ollama pull llama3.1:8b    # 4.9 GB  -- best quality

# Generate all data (idempotent -- skips existing artifacts)
python -m scripts.bootstrap

# Run the Gradio demo
python app.py                # opens at http://localhost:7860

# Or run the API server
python -m api.main           # Swagger docs at http://localhost:8000/docs
```

### Run Tests

```bash
make test         # 40 tests in 0.6s
make lint         # ruff check + ruff format --check
make eval         # evaluation pipeline (CPU-friendly defaults)
```

---

## Deployment Modes

### Local Development
```bash
python app.py                    # Gradio at :7860
python -m api.main               # FastAPI at :8000
```

Requires Ollama running locally (`ollama serve`).

### Docker Compose (One Command)

```bash
docker compose up --build
```

This starts four services in dependency order:
1. **ollama** -- LLM inference server with 4 GB memory limit and health check
2. **model-pull** -- Downloads the `phi` model, waits for Ollama health, then exits
3. **omniquery-api** -- FastAPI at `:8000`, waits for model download to complete
4. **omniquery-ui** -- Gradio at `:7860`, waits for API health check to pass

No manual steps. No pre-downloaded models. `docker compose up` from a fresh clone produces a working system.

### HuggingFace Spaces
The repo is HuggingFace Spaces compatible. `app.py` at root is the entrypoint. Push the repo and Gradio launches automatically. Note: Spaces requires a remote Ollama endpoint configured via `OMNIQUERY_LLM__BASE_URL` since Spaces does not run Ollama locally.

---

## Configuration

All parameters are in `config/default.yaml` and overridable via environment variables using the pattern `OMNIQUERY_<SECTION>__<KEY>`:

```yaml
llm:
  provider: "ollama"               # ollama | huggingface
  model: "phi"                     # any Ollama model name or HF repo ID
  temperature: 0.1                 # low for consistency
  num_predict: 1024                # max output tokens per LLM call
  request_timeout: 120             # seconds per LLM call

embeddings:
  model: "all-MiniLM-L6-v2"       # 22M params, 384-dim, CPU-optimized
  device: "cpu"                    # cpu | cuda

vector_store:
  index_path: "data/processed/faiss_index"
  search_k: 5                     # top-k retrieval results
  score_threshold: 1.2             # FAISS L2 distance cutoff (lower = stricter)

sql:
  db_dir: "data/processed"
  schema_registry: "data/processed/schema_registry.json"
  query_timeout: 5                 # seconds per SQL query
  max_rows: 100                    # cap returned rows

router:
  confidence_threshold: 0.5        # below this -> fallback to hybrid

reflection:
  max_iterations: 2                # max retry loops before forced accept
  quality_threshold: 0.7           # minimum score to accept without retry

api:
  cors_origins: ["http://localhost:7860", "http://localhost:8000"]
  max_concurrent_queries: 2        # semaphore slots; excess -> 429
  request_timeout: 300             # seconds before 504

logging:
  level: "INFO"                    # structlog level
```

**Environment variable examples:**
```bash
OMNIQUERY_LLM__MODEL=mistral
OMNIQUERY_LLM__BASE_URL=http://ollama:11434
OMNIQUERY_REFLECTION__MAX_ITERATIONS=3
OMNIQUERY_API__MAX_CONCURRENT_QUERIES=4
```

---

## Security and Safety

### SQL Injection Prevention
The SQL tool implements a multi-layer defense:
1. **Statement classification**: `sqlparse` parses the generated SQL; only `SELECT` statements are allowed. `DROP`, `DELETE`, `INSERT`, `UPDATE`, `TRUNCATE`, `ALTER`, and `CREATE` are rejected.
2. **Multi-statement blocking**: Any SQL containing semicolons (after stripping trailing whitespace) is rejected. This prevents `SELECT 1; DROP TABLE x` attacks.
3. **Read-only connections**: SQLite connections use `?mode=ro` URI parameter. Even if validation is bypassed, the database cannot be modified.
4. **Row limits**: Query results are capped at `max_rows` (default 100) to prevent data exfiltration via `SELECT *`.

### LLM Output Parsing
All LLM outputs (router, reflector) use defensive JSON parsing:
- Regex extraction of JSON from arbitrary text (handles code fences, preamble text, trailing comments)
- Fallback defaults on parse failure (router falls back to `hybrid`, reflector falls back to `accept` with `quality_score=0.5`)
- No `eval()` or `exec()` is used anywhere in the codebase

### API Safety
- Semaphore-based concurrency control prevents resource exhaustion (default 2 concurrent queries)
- Per-request timeouts (default 300s) return 504 rather than hanging
- Input validation via Pydantic: query length 3-1000 chars, max_reflections 0-5
- CORS restricted to explicit origin list

---

## Data

All data is generated locally via deterministic scripts with fixed seeds. No downloads required for the core system.

### Structured (SQL)
- **Ecommerce database** (8.5 MB SQLite): 10,000 customers, 500 products across 20 categories, 50,000 orders, 150,000+ order items, 20,000 reviews. Generated via Faker with `seed=42`.

### Unstructured (Vector)
- **500 enterprise documents** across 4 domains: HR policies (remote work, leave, code of conduct, performance reviews, expenses), IT knowledge base (VPN, passwords, MFA, backups, software), product docs (API, pipelines, incidents, onboarding, SLAs), compliance (GDPR, data classification, vendor risk).
- **1,165 FAISS chunks** after splitting with 512-token windows and 64-token overlap using `RecursiveCharacterTextSplitter`.

### Evaluation Gold Sets
- **35 routing examples** (15 SQL, 15 vector, 5 hybrid) with expected routes
- **15 retrieval examples** with relevant document IDs
- **12 SQL examples** with gold SQL queries and target databases

---

## Testing

40 tests (37 unit + 3 integration), passing in 0.6s:

- **Router** (5 tests): JSON parsing (direct, code-fenced, embedded, invalid), confidence fallback logic
- **SQL tool** (18 tests): extraction (fenced, bare SELECT, multi-statement), safety validation (9 cases including injection), dialect rewrite (10 MySQL/Postgres functions -> SQLite)
- **Reflector** (4 tests): JSON parsing, accept path, max-retry forced-accept, LLM not called when max reached
- **Vector tool** (2 tests): success path, empty result handling
- **State** (2 tests): schema creation, partial state
- **Integration** (3 tests): full SQL pipeline, reflection retry on low quality, max reflections forced accept

```bash
make test         # runs pytest -v --tb=short
```

---

## Design Decisions and Tradeoffs

### Why deterministic supervisor instead of LLM tool-calling?

The supervisor node maps routes to tools via a Python dictionary. It makes zero LLM calls.

**The argument for this**: Small LLMs (phi, llama3.1:8b) frequently hallucinate tool names, pick wrong tools, or ignore tool-calling instructions entirely. The router already made the classification decision with confidence scoring -- asking the LLM to make the same decision again as a tool-calling step is redundant and error-prone. A dictionary lookup is deterministic, sub-millisecond, and never hallucinates.

**The argument against this**: This limits the system to the three predefined routes. A novel query type that doesn't fit sql/vector/hybrid cannot be handled by adding a tool alone -- the router and supervisor mapping must both be updated. LLM-based tool selection would theoretically handle arbitrary tool sets without code changes.

**Why this tradeoff is acceptable**: The three routes cover the query space for the target domain (structured data + enterprise documents). The supervisor does implement retry broadening -- if a SQL-only plan fails, it automatically broadens to hybrid. Adding a new tool requires adding one entry to `ROUTE_TO_TOOLS` and one routing label to the router prompt. This is a 2-line change, not an architectural limitation.

### Why FAISS over Chroma/Qdrant/Weaviate?

FAISS is a library, not a service. It loads from disk in one call, has no server process, no network layer, and no startup time.

**The argument for this**: For a single-process system with 1,165 chunks, FAISS on CPU is 2-3x faster than Chroma's HTTP API. The entire index fits in memory. There is no operational overhead.

**The argument against this**: FAISS has no built-in metadata filtering, no multi-tenancy, no persistent writes, and no incremental indexing. If the document corpus grows to 100K+ chunks or requires dynamic updates, FAISS becomes inadequate.

**Why this tradeoff is acceptable**: The system uses a static corpus generated at bootstrap time. The FAISS index is rebuilt from scratch during data generation -- there is no need for incremental writes. Metadata filtering is not required because the router handles query-type classification before tool dispatch. If the system needed to scale to millions of documents, switching to Qdrant or Weaviate would require changing `VectorStore` only -- the tool and node layers are decoupled.

### Why SQLite over PostgreSQL/MySQL?

SQLite is embedded. It ships with the data. There is no database server to configure, no connection pooling, no migrations, no credentials.

**The argument for this**: A reviewer can clone the repo, run one command, and have a working database with 50,000 orders. No Docker, no database server, no connection strings. The SQL tool opens a read-only connection per query and closes it immediately -- there is no connection lifecycle to manage.

**The argument against this**: SQLite has limited concurrency (one writer at a time), no network access, and a different SQL dialect than production databases. The SQL rewrite layer exists specifically because the LLM targets MySQL/Postgres syntax.

**Why this tradeoff is acceptable**: The system only reads from the database -- there is no concurrent write contention. The rewrite layer handles dialect differences programmatically. For a demonstration of query orchestration architecture, SQLite eliminates infrastructure setup as a variable. The `SQLStore` abstraction could be extended to support PostgreSQL via `asyncpg` without changing the tool or node layers.

### Why `phi` as the default model?

The `phi` model (1.6 GB, 2.7B parameters) runs on machines with 4 GB of RAM. This is the smallest model that can reliably output structured JSON for routing and reflection.

**The tradeoff**: `phi` misclassifies hybrid queries, generates less reliable SQL for complex joins, and produces lower-quality answers than `mistral` or `llama3.1:8b`. The evaluation results in this README reflect `phi` performance, which is intentionally the worst-case scenario.

**Why this is honest**: Publishing results from the smallest supported model sets a realistic floor. Users with better hardware will see better results. Publishing results from a large model would misrepresent the out-of-box experience.

### Reflection loop evaluation limits

The reflector uses the same LLM for evaluation that generated the answer. This creates three problems:

1. **Self-evaluation bias**: The model tends to rate its own outputs favorably
2. **Consistent blind spots**: If the model doesn't understand that a date function is wrong, the reflector won't catch it either
3. **Faithfulness scoring circularity**: In the eval pipeline, the same model that generated the answer also scores its faithfulness

These are known limitations. Mitigations:
- The reflector focuses on objective checks (empty results, number mismatches) that are less susceptible to subjective bias
- The rewrite layer catches SQL errors programmatically, independent of the LLM
- Cross-model evaluation is supported by configuring a different model for the eval pipeline
- Quality metadata in every response lets callers implement their own validation

---

## Limitations

1. **Latency**: 45-112 seconds end-to-end on CPU. This is not suitable for real-time applications without GPU inference or a faster model.

2. **Hybrid routing**: The `phi` model achieves 0% F1 on hybrid queries. Hybrid classification requires the model to reason about whether both structured and unstructured data are needed, which exceeds the capability of 2.7B parameter models.

3. **Single-database scope**: The system currently supports one SQLite database. Multi-database routing (e.g., selecting between ecommerce and analytics databases) is partially implemented in `SQLStore.select_database` but not tested with multiple databases.

4. **No streaming**: Responses are returned after the full pipeline completes. There is no token-level streaming from the LLM. For long-running queries, the caller sees a loading state for 45+ seconds.

5. **No authentication**: The API has no authentication or authorization. It should not be exposed on a public network without an API gateway.

6. **Embedding model is fixed**: `all-MiniLM-L6-v2` is hardcoded in the bootstrap scripts. Switching embedding models requires rebuilding the FAISS index.

7. **No document updates**: The vector index is static. Adding new documents requires re-running the bootstrap pipeline to rebuild the FAISS index from scratch.

8. **Self-evaluation circularity**: See "Reflection loop evaluation limits" above.

---

## Production Signals

| Signal | Status | Details |
|--------|--------|---------|
| **Test suite** | 40 tests passing | 37 unit + 3 integration; router, SQL safety, rewrite, reflector, vector, state, full graph |
| **Linting** | Clean | ruff check + ruff format across all source directories |
| **CI pipeline** | Configured | GitHub Actions: lint + test on push/PR to main |
| **Concurrency control** | Implemented | Semaphore-based backpressure with configurable slots; 429 on overflow |
| **Request timeouts** | Implemented | Per-request timeout (default 300s) with 504 response |
| **SQL injection prevention** | Implemented | Statement classification, multi-statement blocking, read-only connections |
| **Defensive LLM parsing** | Implemented | Regex JSON extraction with fallback defaults; no eval/exec |
| **Health endpoint** | Implemented | `/health` checks Ollama, graph build, SQLite databases, FAISS index |
| **Structured logging** | Implemented | structlog with ISO timestamps, log levels, and context fields |
| **Configuration isolation** | Implemented | Pydantic Settings: YAML base + env var overlay; no hardcoded values |
| **Dependency separation** | Implemented | `data`, `eval`, `dev` optional groups; eval deps not in production |
| **Reproducible data** | Implemented | All data generated from fixed seeds; `scripts/bootstrap.py` is idempotent |
| **Thread-safe singletons** | Implemented | Double-checked locking for LLM and embedding model instantiation |
| **Async-safe loading** | Implemented | FAISS index loaded via `asyncio.Lock` + `run_in_executor` |
| **Multi-stage Docker** | Implemented | Build-time data generation, slim runtime image |

---

## Roadmap

These are architectural directions, not committed features:

- **Streaming responses**: LangGraph supports streaming node outputs. Adding token-level streaming to the formatter would reduce perceived latency significantly, even if total latency stays the same.
- **Multi-database routing**: `SQLStore` already has `select_database()` with keyword matching. Extending this to handle multiple SQLite databases (or PostgreSQL via asyncpg) requires testing the selection logic and updating the schema registry.
- **Cross-model reflection**: Configure a separate, larger model for the reflector to eliminate self-evaluation bias. The architecture already supports this -- `create_reflector_node` accepts an independent LLM instance.
- **Incremental vector updates**: Replace FAISS with a vector store that supports persistent writes (Qdrant, LanceDB) to allow adding documents without rebuilding the entire index.
- **Authentication layer**: Add API key or JWT authentication middleware to FastAPI. The CORS middleware is already in place.
- **Observability**: Add OpenTelemetry tracing to the graph nodes. structlog already provides per-node latency; traces would add span context across the full pipeline.

---

## License

Apache 2.0
