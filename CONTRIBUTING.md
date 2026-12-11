# Contributing

## Setup and checks (no API keys required)

```bash
pip install -r requirements-dev.txt
ruff check core server eval tests e2e
pytest -q
python -m eval.benchmark
```

## Run the app

```bash
cd frontend && npm ci && npm run build && cd ..
uvicorn server.app:app --reload
```

## Guidelines

- Retrieval changes must keep `python -m eval.benchmark` honest: tune on the dev split only and update the README table from `eval/results.json`.
- The Azure OpenAI agent pipeline (`agents/`, `ingestion/`, `prompts/`) needs `requirements-agent.txt` and keys; keep prompts versioned separately from agent logic.
