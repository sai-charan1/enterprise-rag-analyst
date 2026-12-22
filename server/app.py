"""FastAPI app: workspaces, document upload, question answering with citations, history and stats."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from core import semantic
from core.generate import NOT_FOUND, GenerationError, Generator, check
from core.hybrid import MODES, HybridAnswer
from core.local_index import split_text
from core.semantic import SemanticIndex

from . import db
from .ingest import IngestError, clean_name, read_pages

ROOT = Path(__file__).resolve().parent.parent
MAX_FILES = 20


class WorkspaceIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


class AskIn(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    mode: str = "hybrid"
    top_k: int = Field(default=4, ge=1, le=8)


class FeedbackIn(BaseModel):
    value: int = Field(ge=-1, le=1)


def sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def create_app(db_path: str | Path | None = None, generator: Generator | None = None) -> FastAPI:
    path = Path(db_path or os.getenv("DOCQA_DB", ROOT / "data" / "docqa.sqlite3"))
    db.init(path)
    token = os.getenv("DOCQA_TOKEN", "")
    app = FastAPI(title="Document Q&A", version="3.0.0")
    generator = generator or Generator.from_env()
    ai_daily_limit = int(os.getenv("DOCQA_AI_DAILY_LIMIT", "200"))
    modes = [*MODES, *(["semantic"] if semantic.available() else [])]
    cache: dict[int, tuple[int, SemanticIndex]] = {}  # workspace id -> (chunk count, index)

    def conn():
        c = db.connect(path)
        try:
            yield c
        finally:
            c.close()


    def auth(authorization: str | None = Header(default=None)) -> None:
        if token and authorization != f"Bearer {token}":
            raise HTTPException(401, "missing or invalid token")

    def workspace(c: sqlite3.Connection, wid: int) -> sqlite3.Row:
        row = c.execute("SELECT * FROM workspaces WHERE id = ?", (wid,)).fetchone()
        if row is None:
            raise HTTPException(404, "workspace not found")
        return row

    def index_for(c: sqlite3.Connection, wid: int) -> SemanticIndex:
        count = c.execute("SELECT COUNT(*) FROM chunks WHERE workspace_id = ?", (wid,)).fetchone()[0]
        last = c.execute("SELECT COALESCE(MAX(id), 0) FROM chunks WHERE workspace_id = ?", (wid,)).fetchone()[0]
        key = count * 1_000_003 + last
        hit = cache.get(wid)
        if hit and hit[0] == key:
            return hit[1]
        idx = SemanticIndex()
        pages: dict[tuple[str, int], list[str]] = {}
        for r in c.execute("SELECT source, page, text FROM chunks WHERE workspace_id = ? ORDER BY id", (wid,)):
            pages.setdefault((r["source"], r["page"]), []).append(r["text"])
        from core.local_index import Chunk

        for (source, page), texts in pages.items():
            idx.chunks.extend(Chunk(source, page, t) for t in texts)
        cache[wid] = (key, idx)
        return idx

    def store_document(c: sqlite3.Connection, wid: int, name: str, pages: list[tuple[int, str]], size: int) -> dict:
        pieces = [(p, t) for p, text in pages for t in split_text(text)]
        old = c.execute("SELECT id FROM documents WHERE workspace_id = ? AND name = ?", (wid, name)).fetchone()
        if old:
            c.execute("DELETE FROM documents WHERE id = ?", (old["id"],))
        cur = c.execute(
            "INSERT INTO documents (workspace_id, name, pages, chunks, size_bytes) VALUES (?,?,?,?,?)",
            (wid, name, len(pages), len(pieces), size),
        )
        doc_id = cur.lastrowid
        c.executemany(
            "INSERT INTO chunks (document_id, workspace_id, source, page, text) VALUES (?,?,?,?,?)",
            [(doc_id, wid, name, p, t) for p, t in pieces],
        )
        c.commit()
        cache.pop(wid, None)
        return {"id": doc_id, "name": name, "pages": len(pages), "chunks": len(pieces), "size_bytes": size,
                "replaced": bool(old)}

    api = [Depends(auth)]

    @app.get("/api/health")
    def health():
        return {"status": "ok", "modes": modes, "ai": generator is not None, "auth_required": bool(token)}

    @app.get("/api/workspaces", dependencies=api)
    def list_workspaces(c: sqlite3.Connection = Depends(conn)):
        rows = c.execute(
            "SELECT w.id, w.name, w.created_at, (SELECT COUNT(*) FROM documents d WHERE d.workspace_id = w.id) AS documents "
            "FROM workspaces w ORDER BY w.id").fetchall()
        return [dict(r) for r in rows]

    @app.post("/api/workspaces", status_code=201, dependencies=api)
    def create_workspace(body: WorkspaceIn, c: sqlite3.Connection = Depends(conn)):
        name = body.name.strip()
        if not name:
            raise HTTPException(422, "name is empty")
        try:
            cur = c.execute("INSERT INTO workspaces (name) VALUES (?)", (name,))
        except sqlite3.IntegrityError:
            raise HTTPException(409, "a workspace with this name already exists")
        c.commit()
        return {"id": cur.lastrowid, "name": name, "documents": 0}

    @app.delete("/api/workspaces/{wid}", status_code=204, dependencies=api)
    def delete_workspace(wid: int, c: sqlite3.Connection = Depends(conn)):
        workspace(c, wid)
        c.execute("DELETE FROM chunks WHERE workspace_id = ?", (wid,))
        c.execute("DELETE FROM workspaces WHERE id = ?", (wid,))
        c.commit()
        cache.pop(wid, None)

    @app.get("/api/workspaces/{wid}/documents", dependencies=api)
    def list_documents(wid: int, c: sqlite3.Connection = Depends(conn)):
        workspace(c, wid)
        rows = c.execute("SELECT id, name, pages, chunks, size_bytes, created_at FROM documents WHERE workspace_id = ? ORDER BY name", (wid,))
        return [dict(r) for r in rows]

    @app.post("/api/workspaces/{wid}/documents", status_code=201, dependencies=api)
    async def upload(wid: int, c: sqlite3.Connection = Depends(conn), files: list[UploadFile] = File(...)):
        workspace(c, wid)
        if len(files) > MAX_FILES:
            raise HTTPException(413, f"at most {MAX_FILES} files per upload")
        added, errors = [], []
        for f in files:
            try:
                name = clean_name(f.filename)
                data = await f.read(10 * 1024 * 1024 + 1)
                added.append(store_document(c, wid, name, read_pages(name, data), len(data)))
            except IngestError as exc:
                errors.append(str(exc))
        if not added and errors:
            raise HTTPException(422, "; ".join(errors))
        return {"added": added, "errors": errors}

    @app.post("/api/workspaces/{wid}/samples", status_code=201, dependencies=api)
    def load_samples(wid: int, c: sqlite3.Connection = Depends(conn)):
        workspace(c, wid)
        added = []
        for p in sorted((ROOT / "sample_docs").glob("*.pdf")):
            data = p.read_bytes()
            added.append(store_document(c, wid, p.name, read_pages(p.name, data), len(data)))
        return {"added": added, "errors": []}

    @app.delete("/api/documents/{doc_id}", status_code=204, dependencies=api)
    def delete_document(doc_id: int, c: sqlite3.Connection = Depends(conn)):
        row = c.execute("SELECT workspace_id FROM documents WHERE id = ?", (doc_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "document not found")
        c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        c.commit()
        cache.pop(row["workspace_id"], None)

    @app.post("/api/workspaces/{wid}/ask", dependencies=api)
    def ask(wid: int, body: AskIn, c: sqlite3.Connection = Depends(conn)):
        workspace(c, wid)
        if body.mode not in modes:
            raise HTTPException(422, f"mode must be one of {modes}")
        idx = index_for(c, wid)
        if not idx.chunks:
            raise HTTPException(409, "this workspace has no documents yet")
        t0 = time.perf_counter()
        return finish(c, wid, body.question.strip(), find(idx, body.question, body.top_k, body.mode), t0)

    def find(idx: SemanticIndex, question: str, top_k: int, mode: str) -> HybridAnswer:
        return idx.answer_semantic(question, top_k) if mode == "semantic" else idx.answer(question, top_k=top_k, mode=mode)

    def finish(c: sqlite3.Connection, wid: int, question: str, a: HybridAnswer, t0: float, **extra) -> dict:
        """Log the query and build the response every ask endpoint returns."""
        latency = round((time.perf_counter() - t0) * 1000, 1)
        cur = c.execute(
            "INSERT INTO queries (workspace_id, question, answer, cited_source, cited_page, confidence, refused, mode, latency_ms) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (wid, question, a.text or a.answer, a.cited_source, a.cited_page, a.confidence, int(a.missing), a.mode, latency),
        )
        c.commit()
        return {
            "id": cur.lastrowid,
            "question": question,
            "answer": a.answer if a.missing else a.text,
            "refused": a.missing,
            "confidence": a.confidence,
            "mode": a.mode,
            "latency_ms": latency,
            "citation": None if a.missing else {"source": a.cited_source, "page": a.cited_page},
            # same shape ragcheck expects, so `ragcheck run --url .../ask` works unchanged
            "citations": [] if a.missing else [{"source": a.cited_source, "text": a.text}],
            "corrected_terms": a.corrected,
            "matched_terms": a.matched,
            "evidence": [
                {"source": h.chunk.source, "page": h.chunk.page, "text": h.chunk.text, "score": h.score, "matched": h.matched}
                for h in a.hits
            ],
            **extra,
        }

    @app.post("/api/workspaces/{wid}/ask/stream", dependencies=api)
    def ask_stream(wid: int, body: AskIn, c: sqlite3.Connection = Depends(conn)):
        """Server-sent events: `evidence`, then `token` for each piece of text, then one `done` with the checked answer.

        If the model fails or its answer has no usable citation, `done` carries the extracted answer instead.
        """
        workspace(c, wid)
        if generator is None:
            raise HTTPException(503, "no language model is configured")
        used = c.execute("SELECT COUNT(*) FROM queries WHERE mode = 'ai' AND created_at >= date('now')").fetchone()[0]
        if used >= ai_daily_limit:
            raise HTTPException(429, "the daily limit for AI answers is reached, the other modes still work")
        idx = index_for(c, wid)
        if not idx.chunks:
            raise HTTPException(409, "this workspace has no documents yet")
        question = body.question.strip()

        def events():
            # The request's connection may be closed before a stream ends, so use one that lives as long as it does.
            db_conn = db.connect(path)
            try:
                t0 = time.perf_counter()
                base = find(idx, question, max(body.top_k, 6), "semantic" if "semantic" in modes else "hybrid")
                yield sse("evidence", {"passages": [{"source": h.chunk.source, "page": h.chunk.page} for h in base.hits]})
                passages = [h.chunk.text for h in base.hits]
                parts: list[str] = []
                first_ms, fallback = None, None
                try:
                    if passages:
                        for text in generator.stream(question, passages):
                            first_ms = first_ms or round((time.perf_counter() - t0) * 1000, 1)
                            parts.append(text)
                            yield sse("token", {"text": text})
                except GenerationError as exc:
                    fallback = str(exc)
                text = "".join(parts).strip()
                refused = not fallback and (not passages or text.rstrip(".") == NOT_FOUND)
                report = check(text, passages, question) if text and not refused and not fallback else {"cited": [], "problems": []}
                if not fallback and not refused and not report["cited"]:
                    fallback = "the written answer cited no passage"
                if fallback:
                    base.mode = "ai"
                    result = finish(db_conn, wid, question, base, t0, fallback=fallback, problems=[], cited_passages=[], first_token_ms=first_ms)
                elif refused:
                    a = HybridAnswer(question, semantic.NOT_FOUND, base.confidence, base.hits, True, "ai")
                    result = finish(db_conn, wid, question, a, t0, fallback=None, problems=[], cited_passages=[], first_token_ms=first_ms)
                else:
                    top = base.hits[report["cited"][0] - 1].chunk
                    a = HybridAnswer(question, text, base.confidence, base.hits, False, "ai", base.corrected, base.matched,
                                     text, top.source, top.page)
                    result = finish(db_conn, wid, question, a, t0, fallback=None, problems=report["problems"],
                                    cited_passages=report["cited"], first_token_ms=first_ms)
                    chunks = [base.hits[n - 1].chunk for n in report["cited"]]
                    result["citations"] = [{"source": k.source, "text": k.text} for k in chunks]
                yield sse("done", result)
            finally:
                db_conn.close()

        return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.get("/api/workspaces/{wid}/history", dependencies=api)
    def history(wid: int, c: sqlite3.Connection = Depends(conn), limit: int = 50):
        workspace(c, wid)
        rows = c.execute(
            "SELECT id, question, answer, cited_source, cited_page, confidence, refused, mode, latency_ms, feedback, created_at "
            "FROM queries WHERE workspace_id = ? ORDER BY id DESC LIMIT ?", (wid, max(1, min(limit, 200)))).fetchall()
        return [{**dict(r), "refused": bool(r["refused"])} for r in rows]

    @app.post("/api/queries/{qid}/feedback", dependencies=api)
    def feedback(qid: int, body: FeedbackIn, c: sqlite3.Connection = Depends(conn)):
        cur = c.execute("UPDATE queries SET feedback = ? WHERE id = ?", (body.value or None, qid))
        if cur.rowcount == 0:
            raise HTTPException(404, "query not found")
        c.commit()
        return {"id": qid, "feedback": body.value or None}

    @app.get("/api/workspaces/{wid}/stats", dependencies=api)
    def stats(wid: int, c: sqlite3.Connection = Depends(conn)):
        workspace(c, wid)
        rows = c.execute("SELECT latency_ms, refused, confidence, feedback FROM queries WHERE workspace_id = ?", (wid,)).fetchall()
        lat = sorted(r["latency_ms"] for r in rows)

        def pct(p: float) -> float:
            return round(lat[min(len(lat) - 1, int(p / 100 * len(lat)))], 1) if lat else 0.0

        n = len(rows)
        docs = c.execute("SELECT COUNT(*), COALESCE(SUM(chunks),0) FROM documents WHERE workspace_id = ?", (wid,)).fetchone()
        return {
            "queries": n,
            "refusal_rate": round(sum(r["refused"] for r in rows) / n, 3) if n else 0.0,
            "avg_confidence": round(sum(r["confidence"] for r in rows) / n, 3) if n else 0.0,
            "latency_p50_ms": pct(50), "latency_p95_ms": pct(95),
            "helpful": sum(1 for r in rows if r["feedback"] == 1), "not_helpful": sum(1 for r in rows if r["feedback"] == -1),
            "documents": docs[0], "chunks": docs[1],
        }

    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def spa(full_path: str):
            if full_path.startswith("api/"):
                raise HTTPException(404, "not found")
            target = (dist / full_path).resolve()
            if full_path and dist.resolve() in target.parents and target.is_file():
                return FileResponse(target)
            return FileResponse(dist / "index.html")

    return app


app = create_app()
