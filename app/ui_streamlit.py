"""Streamlit UI for the Enterprise RAG Analyst.

Two modes:
- Local (no keys): BM25 retrieval with an extractive, cited answer. Works offline.
- Agent (Azure OpenAI): the multi-agent supervisor pipeline over a Chroma index.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.local_index import LocalIndex  # noqa: E402

st.set_page_config(page_title="Enterprise RAG Analyst", layout="wide")

st.markdown(
    """
    <style>
    .block-container {padding-top: 2rem; max-width: 1100px;}
    .ev {border-left: 3px solid #4f46e5; padding: .4rem .8rem; margin: .4rem 0; background: #f8fafc;}
    .src {font-size: .8rem; color: #475569;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Enterprise RAG Analyst")
st.caption("Ask questions over policy and finance PDFs. Every answer cites its source and page.")

if "index" not in st.session_state:
    st.session_state.index = LocalIndex()
    st.session_state.files = []
index: LocalIndex = st.session_state.index

with st.sidebar:
    st.header("1. Documents")
    azure_ready = all(os.getenv(k) for k in ("AZURE_OPENAI_API_KEY", "AZURE_OPENAI_ENDPOINT"))
    mode = st.radio(
        "Answer mode",
        ["Local (no keys)", "Agent (Azure OpenAI)"],
        index=0,
        help="Local mode returns the best-matching sentence with its citation. "
        "Agent mode runs the multi-agent supervisor and needs Azure OpenAI credentials.",
    )
    if mode.startswith("Agent") and not azure_ready:
        st.warning("Set AZURE_OPENAI_API_KEY and AZURE_OPENAI_ENDPOINT to use agent mode.")

    uploads = st.file_uploader("Upload PDFs", type="pdf", accept_multiple_files=True)
    c1, c2 = st.columns(2)
    if c1.button("Index uploads", type="primary", disabled=not uploads):
        for f in uploads:
            if f.name not in st.session_state.files:
                n = index.add_pdf(f, f.name)
                st.session_state.files.append(f.name)
                st.success(f"{f.name}: {n} chunks")
    if c2.button("Load samples"):
        for p in sorted((ROOT / "sample_docs").glob("*.pdf")):
            if p.name not in st.session_state.files:
                index.add_pdf(str(p), p.name)
                st.session_state.files.append(p.name)
    if st.session_state.files:
        st.markdown("**Indexed**")
        for name in st.session_state.files:
            st.write(f"- {name}")
        st.caption(f"{len(index.chunks)} chunks")

st.header("2. Ask a question")
question = st.text_input("Question", placeholder="How many days of annual leave do I get?")
top_k = st.slider("Evidence chunks", 1, 8, 4)

if st.button("Ask", type="primary"):
    if not index.chunks:
        st.error("Index at least one PDF first (or click Load samples).")
    elif not question.strip():
        st.error("Enter a question.")
    else:
        t0 = time.time()
        if mode.startswith("Agent") and azure_ready:
            try:
                from agents.supervisor_agent import run_supervisor_pipeline
                from ingestion.ingestion import buildvectorstore
                from langchain_core.documents import Document

                docs = [Document(page_content=c.text, metadata={"source": c.source, "page": c.page}) for c in index.chunks]
                raw = run_supervisor_pipeline(question, buildvectorstore(docs, persistdir=str(ROOT / "data" / "chroma_db")), docs)
                parsed = json.loads(raw)
                answer, confidence = parsed.get("answer", raw), parsed.get("confidence_score", 0.0)
                evidence = [(c.get("source", "?"), None, c.get("text", ""), c.get("score", 0.0)) for c in parsed.get("top_chunks", [])]
                missing = False
            except Exception as e:  # show the real reason
                st.error(f"Agent mode failed: {e}")
                st.stop()
        else:
            res = index.answer(question, top_k=top_k)
            answer, confidence, missing = res.answer, res.confidence, res.missing
            evidence = [(h.chunk.source, h.chunk.page, h.chunk.text, h.score) for h in res.hits]
        latency = time.time() - t0

        left, right = st.columns([3, 1])
        with left:
            st.subheader("Answer")
            (st.warning if missing else st.success)(answer)
        with right:
            st.metric("Confidence", f"{confidence:.2f}")
            st.metric("Latency", f"{latency * 1000:.0f} ms")

        st.subheader("Evidence")
        if not evidence:
            st.info("Nothing in the indexed documents matched this question.")
        for src, page, text, score in evidence:
            loc = f"{src} p.{page}" if page else src
            st.markdown(f"<div class='ev'><div class='src'>{loc} &middot; score {score:.2f}</div>{text}</div>", unsafe_allow_html=True)
