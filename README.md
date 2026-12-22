# DocQA: document Q&A with cited answers

Upload PDF, TXT or MD files, ask questions in plain language, and get a short answer with the file and page it came from. When it finds no good match it says so instead of guessing.

FastAPI + SQLite backend, React UI, hybrid retrieval (BM25 + character n-grams, fused with reciprocal rank fusion). It runs with no API keys and no model downloads. Two upgrades are optional: semantic search, and answers written by an LLM, streamed as they are generated and then checked.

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

### Optional: semantic search

`pip install -r requirements-semantic.txt` adds a Semantic mode. It fuses BM25, character n-grams and [WordLlama](https://github.com/dleemiller/WordLlama) embeddings (256 dimensions, CPU only). The tokenizer file is downloaded once on first use.

### Optional: AI answers

Works with any OpenAI-compatible endpoint:

```bash
export DOCQA_LLM_URL=https://api.groq.com/openai/v1/chat/completions
export DOCQA_LLM_MODEL=llama-3.3-70b-versatile
export DOCQA_LLM_API_KEY=...
```

* The top passages go to the model. The answer streams to the browser over server-sent events.
* After the last token, code checks that every sentence cites a passage that exists and that every number appears in the passage it cites. Problems are shown next to the answer.
* If the model fails, is cut off, or cites nothing, the app shows the extracted sentence instead and says why.
* `DOCQA_AI_DAILY_LIMIT` (default 200) caps AI answers per day across the server.
* Retrieved passages are sent to the endpoint you configure. The other modes send nothing anywhere.

The checks do not prove an answer is right. A wrong claim with no number in it can still pass.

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

### Semantic search

Two more question files bring the total to 119: 36 paraphrases that avoid the documents' wording and 12 more unanswerable ones. They were committed before the semantic index was run on them. Settings are tuned on 60 dev questions. These are the 59 test questions (`python -m eval.semantic_benchmark`):

| Right answers | Lexical | Semantic |
|---|---|---|
| Direct | 19/21 | 20/21 |
| Typo | 1/2 | 1/2 |
| Paraphrase | 2/22 | 5/22 |
| Unanswerable (refused) | 11/14 | 13/14 |
| **All** | **33/59** | **39/59** |

Semantic search fixes 7 questions and breaks 1 (exact McNemar p = 0.07), so this is a likely gain, not a proven one. Paraphrases are still mostly wrong, and the right passage is ranked first for 8 of 22 in both modes. Averaged word vectors are not enough. A transformer encoder or reranker is the next step.

The AI answers have been tested only against a local fake server. `python -m eval.ai_benchmark` measures them with a real model, and no result is claimed until that is run.

## Known limits

- **Small, hand-written set.** 35 test questions, one author, one corpus. Treat the numbers as a regression check, not a general accuracy claim.
- **The default mode has no semantic matching.** Synonyms and paraphrases fail ("pension" vs "retirement" contributions). Paraphrase accuracy is 2/4 on test and 3/8 over all cases.
- **Refusal is lexical.** 3 of 8 unanswerable test questions still got an answer (for example about a company car or smoking policy), and some answerable ones, such as minimum password length, are refused because their wording overlaps too little with the text. A reranker, embeddings or an LLM verifier would be the next step; they were not possible in the environment this was built in.
- Except in AI mode, answers are single extracted sentences, not generated text.

## Tests

```bash
pip install -r requirements-dev.txt
ruff check core server eval tests e2e
pytest -q                                   # 42 tests: retrieval, ingestion, API, streaming, citation checks
python -m eval.benchmark                    # retrieval benchmark
python e2e/run_ui.py http://127.0.0.1:8000 e2e/out   # browser test, saves screenshots
```

## Optional: Azure OpenAI agent mode

`agents/`, `ingestion/` and `prompts/` hold an earlier multi-agent pipeline (DeepAgents supervisor over Chroma with Azure OpenAI). It is a separate path that needs Azure OpenAI credentials, is not wired into the web app, and is not part of the test suite. Dependencies are in `requirements-agent.txt`.
