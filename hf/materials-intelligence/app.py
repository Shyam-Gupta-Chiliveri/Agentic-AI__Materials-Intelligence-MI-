"""Start the Materials Intelligence Streamlit desk (apps/agentic_materials_app.py)
and the standards desk (apps/rag_server.py) behind one port.

The Space is declared as a Gradio Space so it can run on ZeroGPU, but the page
it serves is the original Streamlit app on the Space port. /rag/ask and
/rag/health go to the standards desk.
"""

import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ["PYTHONPATH"] = str(ROOT) + os.pathsep + os.environ.get("PYTHONPATH", "")
os.environ.setdefault("STREAMLIT_BROWSER_GATHER_USAGE_STATS", "false")

import spaces  # noqa: E402


@spaces.GPU(duration=30)
def zero_gpu_hold(tick: str = "ready") -> str:
    """ZeroGPU only boots a Space that registers a GPU function. Inference runs on CPU."""
    return tick


# Gradio's launch normally sends this report; the proxy below takes the port instead.
if spaces.zero.zerogpu_mode_enabled():
    spaces.zero.startup()

PORT = int(os.environ.get("GRADIO_SERVER_PORT", "7860"))
STREAMLIT_PORT = int(os.environ.get("STREAMLIT_INTERNAL_PORT", "8501"))
RAG_PORT = int(os.environ.get("RAG_PORT", "8001"))

STREAMLIT_CMD = [
    sys.executable,
    "-m",
    "streamlit",
    "run",
    str(ROOT / "apps" / "agentic_materials_app.py"),
    "--server.port",
    str(STREAMLIT_PORT),
    "--server.address",
    "127.0.0.1",
    "--server.headless",
    "true",
    "--server.enableCORS",
    "false",
    "--server.enableXsrfProtection",
    "false",
]
RAG_CMD = [sys.executable, str(ROOT / "apps" / "rag_server.py")]


def start_rag():
    return subprocess.Popen(RAG_CMD, env=dict(os.environ, RAG_PORT=str(RAG_PORT)))


streamlit = subprocess.Popen(STREAMLIT_CMD)
rag = start_rag()

for _ in range(240):
    if streamlit.poll() is not None:
        sys.exit(streamlit.returncode or 1)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{STREAMLIT_PORT}/_stcore/health", timeout=2) as reply:
            if reply.status == 200:
                break
    except Exception:
        time.sleep(0.5)

from aiohttp import web  # noqa: E402

from space_proxy import build_app  # noqa: E402

app = build_app(f"http://127.0.0.1:{STREAMLIT_PORT}", f"http://127.0.0.1:{RAG_PORT}")


async def watch(app):
    import asyncio

    async def loop():
        global rag
        while True:
            await asyncio.sleep(5)
            if streamlit.poll() is not None:
                os._exit(1)
            if rag.poll() is not None:
                rag = start_rag()

    task = asyncio.ensure_future(loop())
    yield
    task.cancel()


app.cleanup_ctx.append(watch)
web.run_app(app, host="0.0.0.0", port=PORT, print=None)
