"""MCP server for the materials case desk.

Exposes operations on systems that are already running: the Hugging Face
Spaces, the GitHub Pages apps, Grafana Synthetic Monitoring, the hardness-only
HV10 model, the standards API, the motor-session file, the knowledge graph,
and the n8n workflow export.

It does not create infrastructure, execute the n8n workflow, or report
virtual-machine CPU, disk, or Kubernetes pod counts.
"""

from __future__ import annotations

import csv
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

USER_AGENT = "materials-mcp/1.0"
HTTP_TIMEOUT = 20.0
RAG_TIMEOUT = 90.0


def _prepare_imports():
    """Import the installed ``mcp`` package even though this directory is named mcp/."""
    root = Path(__file__).resolve().parent.parent
    here = Path(__file__).resolve().parent
    blocked = {root.resolve(), here.resolve()}
    kept: list[str] = []
    for entry in sys.path:
        try:
            resolved = Path(entry).resolve() if entry else Path.cwd().resolve()
        except OSError:
            kept.append(entry)
            continue
        if resolved in blocked:
            continue
        kept.append(entry)
    sys.path[:] = kept
    try:
        from mcp.server.mcpserver import MCPServer
    except ModuleNotFoundError:
        from mcp.server.fastmcp import FastMCP as MCPServer  # mcp < 2
    root_s = str(root)
    if root_s not in sys.path:
        sys.path.append(root_s)
    return MCPServer, root


MCPServer, ROOT = _prepare_imports()

# Hardness-only axle model. Same coefficients as the case desk.
# ductile = intercept + coef * ((hv - mean) / scale), clipped to 0–100.
# brittle = 100 - ductile.
# This is not the notebook model. That model needs bending force.
HV_MEAN = 639.2640973010601
HV_SCALE = 30.649748669752107
HV_COEF = -5.278270897833233
HV_INTERCEPT = 27.44733719995966

RAG_ASK = "https://shyam-sunder-chiliveri-materials-intelligence.hf.space/rag/ask"
GRAFANA_ORIGIN = "https://braveplateau1456.grafana.net"
GRAFANA_TOKEN_PATH = Path.home() / ".config" / "materials-grafana-cloud.token"
N8N_PUBLIC_URL = "https://n8n-production-9be6e9f7.up.railway.app/workflow/MrNM1LaRA2jejZy7"
PROBE_SUCCESS_QUERY = 'probe_success{project="materials-intelligence"}'
PROBE_DURATION_QUERY = 'probe_duration_seconds{project="materials-intelligence"}'

HARDNESS_METHODS = {
    "6507": "Vickers",
    "6506": "Brinell",
    "6508": "Rockwell",
}

# Public deployments. probe_url is what the health tool requests.
# Inference for HV10 is in-process; these URLs are the running applications.
SERVICES: list[dict] = [
    {
        "id": "materials-desk",
        "kind": "deployment",
        "role": "Production case desk (Streamlit). Specialists: standards, knowledge graph, hardness-only fracture model, SEM vision, motor twin, critic.",
        "url": "https://shyam-sunder-chiliveri-materials-intelligence.hf.space",
    },
    {
        "id": "standards-api",
        "kind": "api",
        "role": "Production standards retrieval. POST /rag/ask on the case desk. Health is GET /rag/health. Groq runs on that Space, not in this process.",
        "url": RAG_ASK,
        "probe_url": "https://shyam-sunder-chiliveri-materials-intelligence.hf.space/rag/health",
    },
    {
        "id": "sem-classifier",
        "kind": "deployment",
        "role": "SEM U-Net classifier UI on Hugging Face. The Space is Streamlit and has no public inference API. classify_sem runs a local ONNX file when SEM_ONNX_PATH is set.",
        "url": "https://shyam-sunder-chiliveri-sem-classifier.hf.space",
    },
    {
        "id": "standards-desk",
        "kind": "deployment",
        "role": "Static standards desk. Its questions are answered by the standards API on the case desk.",
        "url": "https://shyam-sunder-chiliveri-materials-standards.static.hf.space",
    },
    {
        "id": "snowflake-cortex",
        "kind": "deployment",
        "role": "Published Snowflake Cortex materials page on GitHub Pages.",
        "url": "https://shyam-gupta-chiliveri.github.io/Snowflake-Cortex-Materials-Copilot/",
    },
    {
        "id": "sap-btp-quality",
        "kind": "deployment",
        "role": "Published SAP BTP Quality Copilot page on GitHub Pages.",
        "url": "https://shyam-gupta-chiliveri.github.io/SAP-BTP-Quality-Copilot/",
    },
    {
        "id": "axle-fracture-ml",
        "kind": "deployment",
        "role": "Published axle-fracture page on GitHub Pages. predict_axle_fracture on this server is the hardness-only HV10 model, not the notebook model.",
        "url": "https://shyam-gupta-chiliveri.github.io/axle-fracture-ml/",
    },
    {
        "id": "security-toolchain",
        "kind": "deployment",
        "role": "Published Agentic AI Security Toolchain page on GitHub Pages.",
        "url": "https://shyam-gupta-chiliveri.github.io/Agentic-AI-Security-Toolchain/",
    },
    {
        "id": "grafana-synthetic-board",
        "kind": "monitoring",
        "role": "Grafana Cloud public dashboard. probe_service_health reads Synthetic Monitoring HTTP checks from this stack, not virtual-machine CPU.",
        "url": "https://braveplateau1456.grafana.net/public-dashboards/8c4f4dcd20e6413d853695ce83fe5345",
    },
    {
        "id": "grafana-workload-board",
        "kind": "monitoring",
        "role": "Grafana Cloud public dashboard. This server does not report Kubernetes pod counts or CPU from it.",
        "url": "https://braveplateau1456.grafana.net/public-dashboards/6179a4a3f5904d0290cab034f057fb56",
    },
    {
        "id": "n8n-plant-workflow",
        "kind": "workflow",
        "role": "Public n8n canvas. describe_n8n_workflow reads the repository export and does not execute the workflow.",
        "url": N8N_PUBLIC_URL,
    },
    {
        "id": "hardness-only-hv10",
        "kind": "model",
        "role": "Hardness-only linear model (Mean HV10 to ductile % and brittle %). Served inside the case desk and by predict_axle_fracture. Not a separate model URL, and not the notebook model that needs bending force.",
        "url": "https://shyam-sunder-chiliveri-materials-intelligence.hf.space",
        "inference_tool": "predict_axle_fracture",
    },
]

server = MCPServer(
    "materials-intelligence",
    instructions=(
        "Tools for the materials case desk that is already deployed. "
        "Use them for deployment inventory, production health checks, "
        "hardness-only HV10 inference, standards retrieval, SEM ONNX inference "
        "when a local weights file is configured, motor-session evaluation, "
        "the knowledge graph, claim evaluation, and a read-only n8n description. "
        "Grafana results are Synthetic Monitoring HTTP checks. "
        "Do not treat them as virtual-machine CPU or Kubernetes pod counts."
    ),
)


def _probe_url(service: dict) -> str:
    return service.get("probe_url") or service["url"]


def _http_probe(url: str, timeout: float = HTTP_TIMEOUT) -> dict:
    started = time.perf_counter()
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            elapsed_ms = int((time.perf_counter() - started) * 1000)
            status = int(response.status)
            return {
                "url": url,
                "final_url": response.geturl(),
                "status": status,
                "ok": 200 <= status < 400,
                "elapsed_ms": elapsed_ms,
            }
    except urllib.error.HTTPError as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "url": url,
            "status": int(exc.code),
            "ok": False,
            "elapsed_ms": elapsed_ms,
            "error": str(exc.reason),
        }
    except Exception as exc:
        elapsed_ms = int((time.perf_counter() - started) * 1000)
        return {
            "url": url,
            "status": None,
            "ok": False,
            "elapsed_ms": elapsed_ms,
            "error": f"{type(exc).__name__}: {exc}",
        }


def _read_grafana_token() -> str | None:
    if not GRAFANA_TOKEN_PATH.is_file():
        return None
    token = GRAFANA_TOKEN_PATH.read_text(encoding="utf-8").strip()
    return token or None


def _redact(text: str, token: str | None) -> str:
    if token and token in text:
        return text.replace(token, "[redacted]")
    return text


def _grafana_get(token: str, path: str) -> tuple[int | None, object]:
    request = urllib.request.Request(
        GRAFANA_ORIGIN + path,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=HTTP_TIMEOUT) as response:
            body = response.read().decode("utf-8", "replace")
            return int(response.status), json.loads(body)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")[:300]
        return int(exc.code), {"error": _redact(raw, token) or str(exc.reason)}
    except Exception as exc:
        return None, {"error": _redact(f"{type(exc).__name__}: {exc}", token)}


def _prometheus_uid(token: str) -> str | None:
    status, payload = _grafana_get(token, "/api/datasources")
    if status != 200 or not isinstance(payload, list):
        return None
    fallback = None
    for source in payload:
        if source.get("type") != "prometheus":
            continue
        uid = str(source.get("uid") or "")
        name = str(source.get("name") or "")
        if "usage" in uid or "usage" in name:
            continue
        if uid == "grafanacloud-prom" or name.endswith("-prom"):
            return uid
        fallback = fallback or uid
    return fallback


def _prom_query(token: str, uid: str, query: str) -> tuple[int | None, object]:
    path = (
        f"/api/datasources/proxy/uid/{urllib.parse.quote(uid)}/api/v1/query?"
        + urllib.parse.urlencode({"query": query})
    )
    return _grafana_get(token, path)


def _series(payload: object) -> list[dict]:
    if not isinstance(payload, dict):
        return []
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    result = data.get("result") if isinstance(data, dict) else None
    return result if isinstance(result, list) else []


def _grafana_synthetic(token: str) -> dict:
    uid = _prometheus_uid(token)
    if not uid:
        return {
            "available": False,
            "reason": "Grafana token did not resolve a Prometheus datasource for synthetic checks.",
        }
    status, payload = _prom_query(token, uid, PROBE_SUCCESS_QUERY)
    if status != 200 or not isinstance(payload, dict) or payload.get("status") != "success":
        reason = "Synthetic Monitoring query failed."
        if isinstance(payload, dict) and payload.get("error"):
            reason = str(payload["error"])[:240]
        return {"available": False, "reason": reason}
    checks = []
    for item in _series(payload):
        metric = item.get("metric") if isinstance(item, dict) else {}
        value = item.get("value") if isinstance(item, dict) else None
        raw = value[1] if isinstance(value, list) and len(value) > 1 else None
        observed = value[0] if isinstance(value, list) and value else None
        checks.append(
            {
                "app": metric.get("app") or metric.get("job"),
                "instance": metric.get("instance"),
                "probe": metric.get("probe"),
                "up": str(raw) == "1",
                "probe_success": raw,
                "observed_unix": observed,
            }
        )
    duration_by_instance: dict[str, float] = {}
    d_status, d_payload = _prom_query(token, uid, PROBE_DURATION_QUERY)
    if d_status == 200:
        for item in _series(d_payload):
            metric = item.get("metric") if isinstance(item, dict) else {}
            value = item.get("value") if isinstance(item, dict) else None
            instance = metric.get("instance")
            if not instance or not isinstance(value, list) or len(value) < 2:
                continue
            try:
                duration_by_instance[str(instance)] = round(float(value[1]), 3)
            except (TypeError, ValueError):
                continue
    for check in checks:
        instance = check.get("instance")
        if instance in duration_by_instance:
            check["duration_seconds"] = duration_by_instance[instance]
    return {
        "available": True,
        "source": "Grafana Synthetic Monitoring probe_success",
        "project": "materials-intelligence",
        "note": (
            "These are HTTP checks from Grafana Synthetic Monitoring. "
            "They are not virtual-machine CPU, disk, uptime, or Kubernetes pod counts."
        ),
        "checks": checks,
    }


def _post_json(url: str, payload: dict, timeout: float) -> tuple[int, object]:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8", "replace")
            return int(response.status), json.loads(body)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")[:500]
        return int(exc.code), {"error": raw or str(exc.reason)}
    except Exception as exc:
        return 0, {"error": f"{type(exc).__name__}: {exc}"}


def _local_standards(query: str, top_k: int) -> dict | None:
    index_dir = ROOT / "faiss_index_local"
    if not (index_dir / "index.faiss").is_file():
        return None
    try:
        from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
        from langchain_community.vectorstores import FAISS
    except Exception as exc:
        return {
            "ok": False,
            "deployment": "local-faiss",
            "message": (
                "The live standards API failed, and the local FAISS index is present "
                f"but its libraries are not installed ({type(exc).__name__}: {exc})."
            ),
        }
    embeddings = FastEmbedEmbeddings(model_name="BAAI/bge-small-en-v1.5")
    db = FAISS.load_local(str(index_dir), embeddings, allow_dangerous_deserialization=True)
    hits = db.similarity_search_with_score(query, k=max(1, int(top_k)))
    passages = []
    for doc, score in hits:
        source = doc.metadata.get("source", "?")
        passages.append(
            {
                "source": Path(str(source)).name,
                "page": int(doc.metadata.get("page", 0)) + 1,
                "score": round(float(score), 3),
                "text": doc.page_content[:700],
            }
        )
    return {
        "ok": True,
        "deployment": "local-faiss",
        "query": query,
        "passages": passages,
        "note": "Live /rag/ask was unavailable. These passages are from the local index in this repository.",
    }


def _onnx_path() -> Path | None:
    configured = os.environ.get("SEM_ONNX_PATH", "").strip()
    candidates = []
    if configured:
        candidates.append(Path(configured).expanduser())
    candidates.extend(
        [
            ROOT / "sem_output" / "models" / "sem_unet.onnx",
            ROOT / "hf" / "sem-classifier" / "sem_output" / "models" / "sem_unet.onnx",
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    return None


_SEM_SESSION = None
_SEM_SESSION_PATH: str | None = None


def _sem_session(path: Path):
    global _SEM_SESSION, _SEM_SESSION_PATH
    key = str(path.resolve())
    if _SEM_SESSION is not None and _SEM_SESSION_PATH == key:
        return _SEM_SESSION
    import onnxruntime as ort

    _SEM_SESSION = ort.InferenceSession(key, providers=["CPUExecutionProvider"])
    _SEM_SESSION_PATH = key
    return _SEM_SESSION


def _load_sem_rgb(path: Path):
    """512×512 RGB uint8, matching the classifier Space when OpenCV is installed."""
    import numpy as np

    try:
        import cv2

        image = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
        if image is None:
            raise RuntimeError("OpenCV could not read the image")
        if image.ndim == 2:
            rgb = cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
        elif image.shape[2] == 4:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGRA2RGB)
        else:
            rgb = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
        return cv2.resize(rgb, (512, 512)), "opencv"
    except Exception:
        from PIL import Image

        rgb = np.asarray(Image.open(path).convert("RGB").resize((512, 512)))
        return rgb, "pillow"


def _standard_findings(claim: str) -> list[dict]:
    text = claim.lower()
    numbers = list(re.finditer(r"\b(650[678])\b", text))
    methods = list(re.finditer(r"\b(vickers|brinell|rockwell)\b", text))
    if not numbers or not methods:
        return []
    findings = []
    for index, number_match in enumerate(numbers):
        number = number_match.group(1)
        previous_end = numbers[index - 1].end() if index else 0
        next_start = numbers[index + 1].start() if index + 1 < len(numbers) else len(text)
        after = [item for item in methods if number_match.end() <= item.start() < next_start]
        before = [item for item in methods if previous_end <= item.start() < number_match.start()]
        chosen = after or before
        if not chosen:
            continue
        method_match = min(chosen, key=lambda item: abs(item.start() - number_match.start()))
        method = method_match.group(1)
        left = min(number_match.end(), method_match.end())
        right = max(number_match.start(), method_match.start())
        between = text[left:right]
        negated = re.search(r"\b(not|n't|never)\b", between) is not None
        correct = HARDNESS_METHODS[number]
        affirms_wrong = (not negated) and method != correct.lower()
        denies_correct = negated and method == correct.lower()
        flagged = affirms_wrong or denies_correct
        if flagged and affirms_wrong:
            message = f"ISO {number} is {correct}, not {method.title()}."
        elif flagged and denies_correct:
            message = f"The claim denies that ISO {number} is {correct}."
        else:
            message = f"ISO {number} is {correct}."
        findings.append(
            {
                "flag": flagged,
                "iso": f"ISO {number}",
                "mentioned_method": method,
                "correct_method": correct,
                "negated": negated,
                "message": message,
            }
        )
    return findings


def _motor_rows() -> list[dict]:
    path = ROOT / "data" / "motor" / "profile_summaries.csv"
    if not path.is_file():
        return []
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def _motor_record(row: dict) -> dict:
    def num(name: str) -> float:
        return float(row[name])

    return {
        "profile_id": int(float(row["profile_id"])),
        "duration_min": num("duration_min"),
        "speed_mean_rpm": num("speed_mean_rpm"),
        "speed_max_rpm": num("speed_max_rpm"),
        "torque_mean_nm": num("torque_mean_nm"),
        "torque_max_nm": num("torque_max_nm"),
        "winding_mean_c": num("winding_mean_c"),
        "winding_max_c": num("winding_max_c"),
        "pm_max_c": num("pm_max_c"),
        "thermal_risk": num("thermal_risk"),
        "shaft_load_risk": num("shaft_load_risk"),
    }


def _motor_interpretation(row: dict) -> str:
    bits = []
    if row["winding_max_c"] >= 120:
        bits.append("Copper windings are very hot (>120 °C) — insulation and thermal stress risk.")
    elif row["winding_max_c"] >= 90:
        bits.append("Winding temperature is elevated.")
    else:
        bits.append("Winding temperature is moderate.")
    if row["shaft_load_risk"] >= 80:
        bits.append("Peak torque is near the session maximum — high mechanical load on the shaft / axle carrier.")
    elif row["shaft_load_risk"] >= 50:
        bits.append("Medium shaft torque load.")
    else:
        bits.append("Shaft torque load is relatively low.")
    return " ".join(bits)


@server.tool()
def list_deployed_services() -> dict:
    """List models and services already in production, with the public URL of each deployment.

    Deployment inventory for production operations. Covers the Hugging Face
    Spaces, the GitHub Pages apps, the Grafana boards, and the n8n canvas.
    The hardness-only HV10 model is included as the model the case desk runs.
    This does not create infrastructure and does not report CPU or pod counts.
    """
    services = []
    for service in SERVICES:
        item = {
            "id": service["id"],
            "kind": service["kind"],
            "role": service["role"],
            "url": service["url"],
        }
        if service.get("inference_tool"):
            item["inference_tool"] = service["inference_tool"]
        services.append(item)
    return {
        "ok": True,
        "services": services,
        "note": "Call probe_service_health to see which of these URLs answer and what the synthetic checks report.",
    }


@server.tool()
def probe_service_health() -> dict:
    """Check production health of the deployed services.

    Monitoring: HTTP GET each public deployment, plus Grafana Synthetic
    Monitoring probe_success when the local Grafana token file is present.
    Does not query virtual-machine CPU, disk, uptime, or Kubernetes pod counts,
    and does not execute the n8n workflow.
    """
    targets = [(service["id"], _probe_url(service)) for service in SERVICES if service["kind"] != "model"]
    http_results = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            pool.submit(_http_probe, url): service_id for service_id, url in targets
        }
        for future in futures:
            result = future.result()
            result["id"] = futures[future]
            http_results.append(result)
    order = {service_id: index for index, (service_id, _url) in enumerate(targets)}
    http_results.sort(key=lambda item: order.get(item["id"], 0))

    token = _read_grafana_token()
    if token is None:
        grafana = {
            "available": False,
            "reason": "Grafana token file is not present, so synthetic metrics were not read.",
        }
    else:
        grafana = _grafana_synthetic(token)

    return {
        "ok": True,
        "http": http_results,
        "grafana_synthetic": grafana,
    }


@server.tool()
def predict_axle_fracture(mean_hv10: float) -> dict:
    """Run inference with the hardness-only axle model and return ductile % and brittle %.

    Evaluation input is Mean HV10 (Vickers, ISO 6507). Output is the fracture
    split used by the case desk: ductile = intercept + coef * ((hv - mean) / scale),
    clipped to 0–100, and brittle = 100 - ductile. This is not the notebook
    model. The notebook model needs bending force. HV10 520 is about 48% ductile
    and 52% brittle.
    """
    hv = float(mean_hv10)
    if hv != hv:  # NaN
        return {"ok": False, "message": "mean_hv10 must be a number."}
    scaled = (hv - HV_MEAN) / HV_SCALE
    ductile = HV_INTERCEPT + HV_COEF * scaled
    ductile = max(0.0, min(100.0, ductile))
    brittle = 100.0 - ductile
    return {
        "ok": True,
        "model": "hardness-only",
        "deployment": "in-process inference, same coefficients as the case desk",
        "mean_hv10": hv,
        "ductile_pct": round(ductile, 2),
        "brittle_pct": round(brittle, 2),
        "label": "Brittle-dominant" if brittle >= ductile else "Ductile-dominant",
        "mean": HV_MEAN,
        "scale": HV_SCALE,
        "coef": HV_COEF,
        "intercept": HV_INTERCEPT,
        "standards": "ISO 6507 is Vickers, ISO 6506 is Brinell, ISO 6508 is Rockwell.",
        "note": "Brittleness is 100 minus ductility. This is not the notebook model, which needs bending force.",
    }


@server.tool()
def search_standards(query: str, top_k: int = 4) -> dict:
    """Retrieve standards text for a materials question from the production API.

    Calls POST /rag/ask on the deployed case desk (the standards retrieval step
    the agent uses). Groq stays on that Space. If that call fails and this
    repository has a local FAISS index whose libraries are installed, returns
    those passages instead. top_k applies only to the local index.
    """
    question = (query or "").strip()
    if not question:
        return {"ok": False, "message": "query is empty."}
    status, payload = _post_json(RAG_ASK, {"question": question[:2000]}, RAG_TIMEOUT)
    if status == 200 and isinstance(payload, dict) and payload.get("answer"):
        answer = str(payload.get("answer") or "")
        if answer.startswith("GROQ_API_KEY is not set"):
            local = _local_standards(question, top_k)
            return local or {
                "ok": False,
                "endpoint": RAG_ASK,
                "message": "The standards API has no Groq key in its environment, and no local index result is available.",
            }
        return {
            "ok": True,
            "deployment": "huggingface-space",
            "endpoint": RAG_ASK,
            "query": question,
            "answer": answer,
            "sources": payload.get("sources") or [],
            "seconds": payload.get("seconds"),
            "pdfs": payload.get("pdfs"),
            "passages_indexed": payload.get("passages"),
        }
    local = _local_standards(question, top_k)
    if local is not None:
        local["live_status"] = status
        return local
    detail = ""
    if isinstance(payload, dict) and payload.get("error"):
        detail = str(payload["error"])[:300]
    return {
        "ok": False,
        "endpoint": RAG_ASK,
        "status": status,
        "message": detail or "The standards API did not return an answer, and no local index was used.",
    }


@server.tool()
def classify_sem(image_path: str) -> dict:
    """Run SEM U-Net inference on a local fracture image when the ONNX weights are available.

    The live classifier deployment is a Streamlit Space with no inference API,
    and the ONNX file is not in git. Set SEM_ONNX_PATH to the local export
    (the same U-Net the Space runs) to score dimple versus cleavage pixels.
    Returns ductile % and brittle % from the segmentation. Does not upload the weights.
    """
    path = Path(image_path).expanduser()
    if not path.is_file():
        return {"ok": False, "message": f"Image not found: {image_path}"}
    weights = _onnx_path()
    if weights is None:
        return {
            "ok": False,
            "message": (
                "SEM weights are not in git and SEM_ONNX_PATH is unset or missing. "
                "The Hugging Face classifier Space has no public inference API, so no pixel share is reported."
            ),
        }
    try:
        import numpy as np

        rgb, preprocessor = _load_sem_rgb(path)
        array = rgb.astype(np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        tensor = ((array - mean) / std).transpose(2, 0, 1)[None].astype(np.float32)
        session = _sem_session(weights)
        logits = session.run(None, {session.get_inputs()[0].name: tensor})[0]
        logits = np.asarray(logits)
        if logits.ndim == 4:
            logits = logits[0]
        segmentation = logits.argmax(0)
        ductile = float((segmentation == 0).mean() * 100)
        brittle = float((segmentation == 1).mean() * 100)
    except Exception as exc:
        return {
            "ok": False,
            "weights": str(weights),
            "message": f"SEM inference failed: {type(exc).__name__}: {exc}",
        }
    return {
        "ok": True,
        "deployment": "local ONNX inference of the SEM U-Net (weights are not in git)",
        "weights": weights.name,
        "preprocessor": preprocessor,
        "file": path.name,
        "label": "Ductile (Dimples)" if ductile >= brittle else "Brittle (Cleavages)",
        "ductile_pct": round(ductile, 2),
        "brittle_pct": round(brittle, 2),
        "note": "Pixel share at 512×512. Brittleness is the cleavage share. This did not call the Streamlit Space.",
    }


@server.tool()
def assess_motor_session(profile_id: int | None = None) -> dict:
    """Evaluate a recorded plant motor session for winding temperature and shaft load.

    Reads data/motor/profile_summaries.csv, the same session summary the motor
    twin uses. Pass profile_id for one driving cycle, or omit it for the hottest
    winding session and the highest-torque session. This is not a live historian query.
    """
    rows = _motor_rows()
    if not rows:
        return {
            "ok": False,
            "message": "Motor summaries are missing. Expected data/motor/profile_summaries.csv.",
        }
    if profile_id is None:
        hottest = max(rows, key=lambda row: float(row["winding_max_c"]))
        hardest = max(rows, key=lambda row: float(row["torque_max_nm"]))
        return {
            "ok": True,
            "source": "data/motor/profile_summaries.csv",
            "n_sessions": len(rows),
            "hottest_winding_session": _motor_record(hottest),
            "highest_torque_session": _motor_record(hardest),
            "note": "Recorded session summaries used by the motor twin. Not a live plant query.",
        }
    match = [row for row in rows if int(float(row["profile_id"])) == int(profile_id)]
    if not match:
        known = sorted(int(float(row["profile_id"])) for row in rows)[:12]
        return {"ok": False, "message": f"Unknown profile_id {profile_id}. Examples on file: {known}."}
    record = _motor_record(match[0])
    record["interpretation"] = _motor_interpretation(record)
    return {"ok": True, "source": "data/motor/profile_summaries.csv", **record}


@server.tool()
def query_knowledge_graph(query: str, max_edges: int = 10) -> dict:
    """Query the knowledge graph the case-desk agent uses at inference time.

    Returns the neighborhood of the materials entities named in the question
    (axle, HV10, ISO methods, SEM fracture, motor). This is the local graph
    in agent/knowledge_graph.py, not a remote graph database.
    """
    question = (query or "").strip()
    if not question:
        return {"ok": False, "message": "query is empty."}
    from agent.knowledge_graph import query_knowledge_graph as run

    result = run(question, max_edges=max(1, int(max_edges)))
    if isinstance(result, dict):
        result.pop("svg", None)
        result.pop("mermaid", None)
        result["deployment"] = "in-process knowledge graph used by the case-desk agent"
    return result


@server.tool()
def critic(
    claim: str = "",
    axle_brittle_pct: float | None = None,
    sem_brittle_pct: float | None = None,
) -> dict:
    """Evaluate a claim before sign-off.

    Flags a hardness-method mix-up. ISO 6507 is Vickers, ISO 6506 is Brinell,
    and ISO 6508 is Rockwell, so the claim "ISO 6508 is Vickers" is flagged.
    When both an axle-model brittle share and an SEM brittle share are given,
    flags a disagreement of 20 percentage points or more, which is the critic
    check the case desk uses between those two signals.
    """
    findings = _standard_findings(claim or "")
    conflict = None
    if axle_brittle_pct is not None and sem_brittle_pct is not None:
        axle = float(axle_brittle_pct)
        sem = float(sem_brittle_pct)
        delta = abs(axle - sem)
        conflict = {
            "conflict": delta >= 20.0,
            "delta_brittle_pct": round(delta, 2),
            "axle_brittle_pct": axle,
            "sem_brittle_pct": sem,
            "threshold_pp": 20.0,
            "message": (
                f"CONFLICT: axle model {axle}% brittle vs SEM {sem}% brittle "
                f"(Δ={delta:.1f} pp). Do not sign off — re-check heat treatment vs surface vs core."
                if delta >= 20.0
                else "Axle model and SEM surface agree within 20 percentage points on brittle share."
            ),
        }
    if not findings and conflict is None:
        return {
            "ok": False,
            "message": (
                "Pass a standards claim, or both axle_brittle_pct and sem_brittle_pct. "
                "ISO 6507 is Vickers, ISO 6506 is Brinell, ISO 6508 is Rockwell."
            ),
        }
    flagged = any(item["flag"] for item in findings) or bool(conflict and conflict["conflict"])
    messages = [item["message"] for item in findings if item["flag"]]
    if conflict and conflict["conflict"]:
        messages.append(conflict["message"])
    if not messages:
        messages.append("Critic: no standards mix-up and no model disagreement to flag.")
    return {
        "ok": True,
        "flagged": flagged,
        "standards": findings,
        "conflict": conflict,
        "message": " ".join(messages),
    }


@server.tool()
def describe_n8n_workflow() -> dict:
    """Describe the deployed n8n plant workflow without executing it.

    Production operations, read-only: the public canvas URL and the node count
    in n8n/plant-workflow.json (the export with credentials and execution
    history removed). Does not call the n8n API and does not need a password.
    """
    path = ROOT / "n8n" / "plant-workflow.json"
    if not path.is_file():
        return {
            "ok": False,
            "public_url": N8N_PUBLIC_URL,
            "message": "n8n/plant-workflow.json is not in this checkout, so the node count is not available.",
        }
    payload = json.loads(path.read_text(encoding="utf-8"))
    workflow = payload[0] if isinstance(payload, list) else payload
    nodes = workflow.get("nodes") or []
    sticky = [node.get("name") for node in nodes if str(node.get("type", "")).endswith("stickyNote")]
    return {
        "ok": True,
        "public_url": N8N_PUBLIC_URL,
        "source": "n8n/plant-workflow.json",
        "name": workflow.get("name"),
        "node_count": len(nodes),
        "sticky_note_count": len(sticky),
        "node_names": [node.get("name") for node in nodes],
        "note": (
            "Node count is from the workflow export in this repository. "
            "The public URL is the canvas. This tool does not execute the workflow."
        ),
    }


def main() -> None:
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
