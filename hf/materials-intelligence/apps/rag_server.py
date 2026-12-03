"""Standards desk. Same retrieval and answer as the original desk, JSON on /ask."""

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from groq import Groq
from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
from langchain_community.vectorstores import FAISS

BASE = Path(__file__).resolve().parent.parent
FAISS_DIR = BASE / "faiss_index_local"
PORT = int(os.getenv("RAG_PORT", "8001"))

STATE = {"db": None, "error": ""}


def extract_answer(msg):
    content = (msg.content or "").strip()
    if not content:
        content = (getattr(msg, "reasoning", None) or "").strip()
    return content


def select_excerpts(db, question):
    """Score every passage, then open every textbook. No book is left out."""
    hits = db.similarity_search_with_score(question, k=db.index.ntotal)
    if not hits:
        return []
    grouped = {}
    for doc, score in hits:
        name = Path(doc.metadata.get("source", "?")).name
        page = doc.metadata.get("page", 0)
        grouped.setdefault(name, []).append((score, page, doc.page_content))
    per_book = []
    for name, items in grouped.items():
        seen_pages = set()
        pages = []
        for score, page, text in sorted(items, key=lambda item: item[0]):
            if page in seen_pages:
                continue
            seen_pages.add(page)
            pages.append((score, name, page, text))
            if len(pages) == 2:
                break
        per_book.append(pages)
    per_book.sort(key=lambda pages: pages[0][0])
    chosen = [pages[0] for pages in per_book]
    # Groq on-demand accepts about 8,000 tokens for one request.
    budget = 22000
    used = sum(len(item[3]) for item in chosen)
    if used > budget:
        allowance = max(500, budget // len(chosen))
        chosen = [(score, name, page, text[:allowance]) for score, name, page, text in chosen]
        used = sum(len(item[3]) for item in chosen)
    for pages in per_book:
        if len(pages) < 2 or used >= budget:
            break
        score, name, page, text = pages[1]
        if used + len(text) > budget:
            break
        chosen.append((score, name, page, text))
        used += len(text)
    chosen.sort(key=lambda item: item[0])
    return chosen


def ask(question):
    db = STATE["db"]
    if db is None:
        return "The knowledge base is still loading.", [], {}
    key = os.getenv("GROQ_API_KEY", "")
    if not key:
        return "GROQ_API_KEY is not set on the server. The desk cannot answer until that environment variable is provided.", [], {}

    chosen = select_excerpts(db, question)
    if not chosen:
        return "No relevant documents found.", [], {}

    context = "\n\n".join(text for _, _, _, text in chosen)
    sources = [f"{name} (Page {page + 1})" for _, name, page, _ in chosen]
    prompt = f"""You are a materials science lab instructor. Every textbook in the library was opened for this question. The excerpts are taken from all of them. Answer from that full reading. If two pages disagree, say so. Do not leave out a fact that one of these textbooks states.

Use the textbook excerpts below to answer the student's question.

Write in the same language as the student question.
Write for a person in the laboratory, in plain sentences a colleague can follow.
Do not repeat the question as a title. Do not open with a heading that restates the question.

If the question compares two methods, begin with two or three sentences that say the difference in everyday words. Then give a markdown table: a header row, a separator row of dashes, and one row per feature. Cells are separated by |. Keep every cell in plain words. Never put a formula inside a table cell.

When the excerpts contain a formula, copy it exactly, including every symbol, and put it on its own line between \\[ and \\]. Do not rearrange it and do not drop a symbol. On the next line, write one sentence that says what the formula calculates, and name every symbol in everyday words, with its unit when the excerpts give one. For example: P is the load in newtons, D is the ball diameter in millimetres, and d is the diameter of the dent. If the excerpts do not contain the formula, do not write one. Say that these pages do not give the formula, and explain the measurement in words. Give each method its own formula block when the excerpts contain one.

Cover the relevant lab steps if the question is about sample preparation
(sectioning, mounting, grinding, polishing, etching, cleaning, safety).
Use details from the excerpts. If the excerpts are incomplete, still answer
from what they do contain and say what is missing.
Write at least 120 words.

Textbook excerpts:
{context}

Student question: {question}

Answer:"""
    completion = Groq(api_key=key).chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.3,
        max_tokens=4096,
        reasoning_format="parsed",
        reasoning_effort="low",
    )
    answer = extract_answer(completion.choices[0].message)
    if not answer:
        answer = (
            "The knowledge base found relevant textbook pages, but the model "
            "returned an empty answer. Try searching again, or ask a more "
            "specific question such as: 'What are the steps for metallographic "
            "sample preparation: cutting, mounting, grinding, polishing and etching?'"
        )
    return answer, sources, {
        "pdfs": STATE.get("pdfs", 0),
        "passages": STATE.get("passages", 0),
    }


def load_index():
    try:
        embeddings = FastEmbedEmbeddings(model_name="BAAI/bge-small-en-v1.5")
        if not ((FAISS_DIR / "index.faiss").is_file() and (FAISS_DIR / "index.pkl").is_file()):
            STATE["error"] = "Knowledge base is missing."
            return
        STATE["db"] = FAISS.load_local(
            str(FAISS_DIR), embeddings, allow_dangerous_deserialization=True
        )
        names = {
            Path(doc.metadata.get("source", "?")).name
            for doc in STATE["db"].docstore._dict.values()
        }
        STATE["pdfs"] = len(names)
        STATE["passages"] = STATE["db"].index.ntotal
    except Exception as exc:
        STATE["error"] = str(exc)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code, body, content_type):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            ready = STATE["db"] is not None
            body = json.dumps({
                "ok": ready,
                "index": ready,
                "key": bool(os.getenv("GROQ_API_KEY", "")),
                "pdfs": STATE.get("pdfs", 0),
                "passages": STATE.get("passages", 0),
                "error": STATE["error"],
            })
            self._send(200 if ready else 503, body, "application/json")
            return
        self._send(404, "Not found", "text/plain; charset=utf-8")

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/ask":
            self._send(404, "Not found", "text/plain; charset=utf-8")
            return
        length = int(self.headers.get("Content-Length", "0") or 0)
        raw = self.rfile.read(min(length, 20000))
        try:
            payload = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, json.dumps({"error": "Please enter a question."}), "application/json")
            return
        question = str(payload.get("question") or "").strip()
        if not question:
            self._send(400, json.dumps({"error": "Please enter a question."}), "application/json")
            return
        started = time.time()
        try:
            answer, sources, meta = ask(question[:2000])
        except Exception as exc:
            answer, sources, meta = f"Error: {exc}", [], {}
        elapsed = time.time() - started
        body = json.dumps({
            "answer": answer,
            "sources": sources,
            "seconds": round(elapsed, 2),
            "words": len(answer.split()),
            "pdfs": meta.get("pdfs", 0),
            "passages": meta.get("passages", 0),
        })
        self._send(200, body, "application/json")


if __name__ == "__main__":
    import threading
    threading.Thread(target=load_index, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
