"""Start the Materials Intelligence Streamlit desk (apps/agentic_materials_app.py).

The Space is declared as a Gradio Space so it can run on ZeroGPU, but the page
it serves is the original Streamlit app on the Space port.
"""

import os
import sys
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


# Gradio's launch normally sends this report; the Streamlit server takes the port instead.
if spaces.zero.zerogpu_mode_enabled():
    spaces.zero.startup()

port = os.environ.get("GRADIO_SERVER_PORT", "7860")
os.execv(
    sys.executable,
    [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(ROOT / "apps" / "agentic_materials_app.py"),
        "--server.port",
        port,
        "--server.address",
        "0.0.0.0",
        "--server.headless",
        "true",
        "--server.enableCORS",
        "false",
        "--server.enableXsrfProtection",
        "false",
    ],
)
