# TrialLens

Cited answers over public clinical-trial records from [ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api).
A demo of retrieval with guardrails, not medical advice and not a product for sale.

## How a question is answered

1. **Plan** (`trials/plan.py`): plain rules turn "phase 3 … recruiting in India" into filters. No model, so the same question always searches the same records.
2. **Retrieve** (`trials/retrieve.py`): Postgres applies the filters first, then pgvector ranks only the trials that are left.
3. **Answer** (`trials/answer.py`): the model writes from those records as quoted JSON. Every sentence must cite a record it was shown. Sentences with no citation, or with an id it was not shown, are removed before anyone sees them.
4. If too little fits, the answer is "The records I have don't cover this.", and the model is not called.

## Agent mode (`POST /agent`)

The model picks one tool at a time: `search_trials`, `get_trial` or `count_trials`. All three only read. After five calls it must answer. The reply carries a trace: tool, arguments, results found, estimated tokens, milliseconds, and the error when a call was refused.

- The model only chooses. Names and arguments are checked in code, and a bad call comes back to it as an error.
- The answer passes the same citation rule as `/ask`, against the records the tools really returned. A count must be a number that `count_trials` returned; that the sentence describes the count correctly is for the evals.
- "Should I join?" and similar questions get one fixed reply (`trials/guard.py`), before any model is called. These are plain rules for English: they can miss an unusual wording, so the prompt forbids advice too.
- Text inside a record stays on its own JSON line. Tests put five attack texts inside a record, then play a model that obeys them: nothing uncited gets out.

## Two choices worth knowing

- **"Recruiting in India" is checked per country.** A trial can be recruiting overall while its sites in India have not opened. In the 10 real records used for tests, that is true of 2 of the 3 diabetes trials listed as recruiting with Indian sites.
- **No approximate vector index.** With a few thousand trials an exact scan of the filtered rows is fast, and an approximate index can return too few rows once filters apply.

## Run it

```bash
docker run -d -p 5432:5432 -e POSTGRES_USER=trials -e POSTGRES_PASSWORD=trials -e POSTGRES_DB=trials_test pgvector/pgvector:pg16
pip install -e ".[dev]" && pytest -q
export DATABASE_URL=postgresql://trials:trials@localhost:5432/trials   # create this database first
python -m trials.ingest data/raw/*/*.json
uvicorn trials.api:app
```

## Web UI (`web/`)

Next.js (App Router, TypeScript): ask box, filter chips, plain-text cited answers, agent trace panel, and `/evals` (reads `evals/last.json`).

```bash
cd web && npm install && npm run dev
```

Set `NEXT_PUBLIC_API_URL` to the FastAPI origin (see `web/.env.example`).

| Setting | Meaning |
|---|---|
| `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL` | any endpoint that speaks the OpenAI chat format; without them `/ask` answers 503 |
| `LLM_PROVIDER` | `openai` (default) or `anthropic` (Anthropic's own format; base URL without `/v1`) |
| `EMBED_BASE_URL`, `EMBED_API_KEY`, `EMBED_MODEL`, `EMBED_DIM`, `EMBED_MIN_SCORE` | the embedding model; without them a word-hashing stand-in is used, which matches words, not meaning |

## Limits

- A citation shows which record a sentence points to. It does not prove that the sentence reads the record correctly; the evals (next) measure that.
- The relevance floor (`EMBED_MIN_SCORE`) must be set from the evals for whichever embedding model is used.
- Test fixtures are real public records with contact names, phones and emails removed.
