# Changelog

## 3.0.0
- AI answers from any OpenAI-compatible model, streamed to the browser with clickable citations
- Citation and number checks on every written answer, with a fallback to the extracted sentence
- Semantic mode: WordLlama embeddings fused with BM25 and n-grams
- 48 new evaluation questions, a semantic benchmark and an AI-answer benchmark

## [2.0.0] - 2026-12-11

- New FastAPI + SQLite backend (workspaces, documents, query history, feedback, stats) with optional bearer-token auth
- New React + Tailwind UI: citations, confidence meter, evidence highlighting, history, insights, dark mode, mobile layout
- Hybrid retrieval (BM25 + character n-grams + reciprocal rank fusion), typo correction, lexical refusal
- Fixed PDF line breaks leaking into answers
- Reproducible benchmark (71 questions, dev/test split) and ragcheck-compatible API responses
- Docker, docker-compose, CI with lint, tests, benchmark and browser end-to-end
- Removed the Streamlit app; the Azure OpenAI agent pipeline is kept but not wired into the app

## [1.0.0] - 2025-06-04

- Extracted `cosine_sim` to `ingestion/utils.py` for lightweight testing
- Added pytest suite and GitHub Actions CI
- Fixed README clone/activate instructions
- Added LICENSE, CONTRIBUTING, `.env.example`
