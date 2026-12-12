# DocQA: document Q&A with cited answers

Upload PDF, TXT or MD files, ask questions in plain language, and get one short answer with the file and page it came from. When the documents do not contain the answer, it says so instead of guessing.

FastAPI + SQLite backend, React UI, hybrid retrieval (BM25 + character n-grams, fused with reciprocal rank fusion). It runs with no API keys and no model downloads.

![Answer with citation](docs/screenshot-answer.png)

## Run it

```bash
pip install -r requirements.txt
cd frontend && npm ci && npm run build && cd ..
uvicorn server.app:app --port 8000          # open http://127.0.0.1:8000
```

Click **Load sample documents**, then ask "How many days of annual leave do I get?".

Or with Docker: `docker compose up --build`.

| Variable | Purpose |
|---|---|
| `DOCQA_DB` | SQLite file path (default `data/docqa.sqlite3`) |
| `DOCQA_TOKEN` | If set, the API requires `Authorization: Bearer <token>` and the UI asks for it |

Development: run `uvicorn` and `npm run dev` in `frontend/` (the dev server proxies `/api`).

## What is in it

- Workspaces, each with its own documents and index; everything persists in SQLite.
- Answer card with citation (file + page), evidence match meter, latency, thumbs up/down.
- Evidence passages with matched terms highlighted; Hybrid / Keyword / Fuzzy modes you can switch between.
- Typo handling by vocabulary correction (edit distance 1), so "equipement" still finds "equipment".
- Refusal when the best sentence covers too little of the question.
- History and Insights tabs (volume, refusal rate, latency, feedback).
- Dark mode, mobile layout, upload validation (type and 10 MB limit).

API: `GET /api/health`, workspaces CRUD, `POST /api/workspaces/{id}/documents`, `POST .../samples`, `POST .../ask`, `GET .../history`, `POST /api/queries/{id}/feedback`, `GET .../stats`. Interactive docs at `/docs`.

## How it works

```
upload -> extract text per page -> sentence-aware chunks -> BM25 index + trigram TF-IDF index (per workspace, SQLite-backed)
question -> typo correction -> BM25 ranking + trigram ranking -> reciprocal rank fusion -> best sentence
         -> coverage check (share of question terms, IDF-weighted, found in that sentence) -> answer or refusal
```

Code: `core/local_index.py` (chunking, BM25), `core/hybrid.py` (n-grams, correction, fusion, refusal), `server/` (API and storage).

## Measured results

71 hand-written questions over the 6 sample documents (55 answerable, 16 not answerable), split 36 dev / 35 test. The refusal threshold (0.28) was tuned on the dev split only. Numbers below are the test split. Reproduce with `python -m eval.benchmark`.

| Mode | hit@1 | hit@3 | MRR | answer correct | correct refusals |
|---|---|---|---|---|---|
| Hybrid | 0.96 | 1.00 | 0.98 | 0.81 | 5/8 |
| Keyword (BM25 only) | 0.93 | 1.00 | 0.96 | 0.78 | 5/8 |
| Fuzzy (n-gram only) | 0.89 | 1.00 | 0.94 | 0.81 | 5/8 |

Hybrid answer accuracy by question type (test): direct 19/21, paraphrase 2/4, typo 1/2.

The same cases also run through [ragcheck](https://github.com/sai-charan1/ragcheck) against the live API (`eval/ragcheck_cases.jsonl`): 45/55 pass over all answerable questions.

## Known limits

- **Small, hand-written set.** 35 test questions, one author, one corpus. Treat the numbers as a regression check, not a general accuracy claim.
- **No semantic matching.** Synonyms and paraphrases fail ("pension" vs "retirement" contributions). Paraphrase accuracy is 2/4 on test and 3/8 over all cases.
- **Refusal is lexical.** 3 of 8 unanswerable test questions still got an answer (for example about a company car or smoking policy), and some answerable ones, such as minimum password length, are refused because their wording overlaps too little with the text. A reranker, embeddings or an LLM verifier would be the next step; they were not possible in the environment this was built in.
- Answers are single extracted sentences, not generated text.

## Tests

```bash
pip install -r requirements-dev.txt
ruff check core server eval tests e2e
pytest -q                                   # 31 tests: retrieval, ingestion, API
python -m eval.benchmark                    # retrieval benchmark
python e2e/run_ui.py http://127.0.0.1:8000 e2e/out   # browser test, saves screenshots
```

## Optional: Azure OpenAI agent mode

`agents/`, `ingestion/` and `prompts/` hold an earlier multi-agent pipeline (DeepAgents supervisor over Chroma with Azure OpenAI). It is a separate path that needs Azure OpenAI credentials, is not wired into the web app, and is not part of the test suite. Dependencies are in `requirements-agent.txt`.
