"""Pure tool functions the agent can call. No Streamlit imports."""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np
import pandas as pd

from agent.knowledge_graph import query_knowledge_graph

BASE_DIR = Path(__file__).resolve().parent.parent
MODELS_DIR = BASE_DIR / "models"
FAISS_DIR = BASE_DIR / "faiss_index_local"
MOTOR_SUMMARY = BASE_DIR / "data" / "motor" / "profile_summaries.csv"
SEM_MODEL_PATH = BASE_DIR / "sem_output" / "models" / "sem_unet.onnx"


# Hardness-only axle model. Do not substitute the notebook model (it needs force).
HV_MEAN = 639.2640973010601
HV_SCALE = 30.649748669752107
HV_COEF = -5.278270897833233
HV_INTERCEPT = 27.44733719995966

FEATURE_COLS = [
    "C %", "Si %", "Mn %", "P %", "S %", "Cr %", "Ni %",
    "Mean HV10", "Min HV10", "Max HV10",
    "Avg Bending Force N", "Min Bending Force N", "Max Bending Force N",
    "Die-casting_encoded", "Diameter_encoded",
]

# Typical 4Cr13 axle chemistry if the user only gives hardness
DEFAULTS = {
    "C %": 0.40, "Si %": 0.35, "Mn %": 0.40, "P %": 0.02, "S %": 0.01,
    "Cr %": 13.0, "Ni %": 0.20,
    "Avg Bending Force N": 4400, "Min Bending Force N": 4100, "Max Bending Force N": 4700,
    "Die-casting_encoded": 0, "Diameter_encoded": 0,
}


def predict_axle_fracture(
    mean_hv10: float | None = None,
    min_hv10: float | None = None,
    max_hv10: float | None = None,
    c_pct: float | None = None,
    si_pct: float | None = None,
    mn_pct: float | None = None,
    p_pct: float | None = None,
    s_pct: float | None = None,
    cr_pct: float | None = None,
    ni_pct: float | None = None,
    avg_bending_force_n: float | None = None,
    die_casting: str | None = None,
    diameter: str | None = None,
) -> dict:
    """Hardness-only ductile/brittle split from Mean HV10.

    ductile = intercept + coef * ((hv - mean) / scale), clipped to 0–100.
    brittle = 100 - ductile.
    This is not the notebook model. That model needs bending force.
    """
    del c_pct, si_pct, mn_pct, p_pct, s_pct, cr_pct, ni_pct
    del avg_bending_force_n, die_casting, diameter
    if mean_hv10 is None and min_hv10 is None and max_hv10 is None:
        return {
            "ok": False,
            "missing": ["mean_hv10"],
            "message": "Need at least Mean HV10 (Vickers hardness) to run the axle model.",
        }

    mean_hv = float(mean_hv10 if mean_hv10 is not None else (min_hv10 or max_hv10))
    z = (mean_hv - HV_MEAN) / HV_SCALE
    ductile = float(np.clip(HV_INTERCEPT + HV_COEF * z, 0.0, 100.0))
    brittle = float(100.0 - ductile)
    label = "Brittle-dominant" if brittle >= ductile else "Ductile-dominant"
    return {
        "ok": True,
        "ductile_pct": round(ductile, 2),
        "brittle_pct": round(brittle, 2),
        "label": label,
        "mean_hv10": mean_hv,
        "model": "hardness-only",
        "mean": HV_MEAN,
        "scale": HV_SCALE,
        "coef": HV_COEF,
        "intercept": HV_INTERCEPT,
        "note": (
            "Hardness-only linear model on Mean HV10. "
            "Brittleness is 100 minus ductility. "
            "This is not the notebook model, which needs bending force. "
            "ISO 6507 is Vickers, ISO 6506 is Brinell, ISO 6508 is Rockwell."
        ),
    }


def estimate_hv10_from_sem(ductile_pct: float) -> dict:
    """Predict Mean HV10 from SEM-derived ductile% using a linear regression
    calibrated on the full 385,000-sample training dataset.

    Calibration (from data):  HV10 = 727.67 − 3.278 × ductile%
    R² = 0.528,  residual σ = ±19.5 HV10  (95% CI ≈ ±38 HV10)
    Training ductile% range: 15–46% (mechanical test); SEM pixel values may
    fall outside this range — extrapolation is noted in the output.
    """
    # Calibration constants from OLS on 385,000 samples
    SLOPE     = -3.2776
    INTERCEPT = 727.67
    RESID_STD = 19.5   # ±1σ prediction interval in HV10

    hv_pred = SLOPE * ductile_pct + INTERCEPT
    hv_lo   = round(hv_pred - RESID_STD, 0)
    hv_hi   = round(hv_pred + RESID_STD, 0)
    hv_mid  = round(hv_pred, 0)
    brittle_pct = round(100.0 - ductile_pct, 1)

    # Metallurgical interpretation
    if hv_mid >= 670:
        temper_note = "High hardness — low tempering temperature or insufficient temper. High brittleness risk."
    elif hv_mid >= 620:
        temper_note = "Mid-to-high hardness — typical hardened + lightly tempered 4Cr13 axle steel."
    elif hv_mid >= 550:
        temper_note = "Mid hardness — well-tempered 4Cr13. Good ductile–brittle balance."
    elif hv_mid >= 450:
        temper_note = "Lower hardness — heavily tempered or longer tempering time. Ductile-dominant behaviour."
    else:
        temper_note = "Low hardness — may indicate over-tempering, annealing, or softer steel grade. Verify composition."

    in_training_range = 15.0 <= ductile_pct <= 46.0
    extrapolation_note = (
        "" if in_training_range else
        f" (Note: SEM ductile% {ductile_pct:.0f}% is outside the training data range "
        f"15–46% — result is an extrapolation.)"
    )

    return {
        "ok": True,
        "sem_ductile_pct": round(ductile_pct, 1),
        "sem_brittle_pct": brittle_pct,
        "estimated_hv10": hv_mid,
        "hv10_range": f"{hv_lo:.0f}–{hv_hi:.0f} HV10",
        "hv10_lower": hv_lo,
        "hv10_upper": hv_hi,
        "calibration": "Linear OLS on 385,000 training samples: HV10 = 727.67 − 3.278 × ductile%  |  R²=0.53  σ=±19.5 HV10",
        "metallurgical_note": temper_note + extrapolation_note,
        "validation": "Confirm with Vickers HV10 test per ISO 6507.",
    }


def _read_sem_gray(path: Path):
    """Grayscale uint8 array from any SEM file (TIFF via tifffile, else OpenCV / PIL)."""
    import cv2
    from PIL import Image

    name = path.name.lower()
    img = None
    if name.endswith((".tif", ".tiff")):
        try:
            import tifffile

            img = tifffile.imread(str(path))
        except Exception:
            img = None
    if img is None:
        img = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if img is None:
        img = np.array(Image.open(path))
    img = np.squeeze(np.asarray(img))
    if img.ndim == 3 and img.shape[0] in (3, 4) and img.shape[-1] not in (3, 4):
        img = np.moveaxis(img, 0, -1)
    if img.ndim == 3 and img.shape[-1] not in (3, 4):
        img = img[0]
    if img.dtype != np.uint8:
        img = img.astype(np.float64)
        lo, hi = float(img.min()), float(img.max())
        img = ((img - lo) / (hi - lo) * 255.0 if hi > lo else np.zeros_like(img)).astype(np.uint8)
    if img.ndim == 3:
        code = cv2.COLOR_BGR2GRAY if img.shape[2] == 3 else cv2.COLOR_BGRA2GRAY
        return cv2.cvtColor(img, code)
    return img


_SEM_SESSION = None


def _sem_session():
    global _SEM_SESSION
    if _SEM_SESSION is None:
        import onnxruntime as ort

        _SEM_SESSION = ort.InferenceSession(str(SEM_MODEL_PATH), providers=["CPUExecutionProvider"])
    return _SEM_SESSION


def classify_sem_image(image_path: str) -> dict:
    """Classify an SEM fracture image as dimples (ductile) or cleavages (brittle).

    U-Net (ResNet50 encoder, scSE decoder) from sem_classifier_final.pth, exported to ONNX.
    Each pixel is dimple (ductile) or cleavage (brittle); the split is the pixel share.
    """
    path = Path(image_path)
    if not path.exists():
        return {"ok": False, "message": f"Image not found: {image_path}"}
    if not SEM_MODEL_PATH.exists():
        return {
            "ok": False,
            "file": path.name,
            "message": "The SEM fracture-classifier weights are missing, so no percentage is reported.",
        }
    import cv2

    try:
        gray = _read_sem_gray(path)
    except Exception:
        return {"ok": False, "message": "Could not read the image."}

    rgb = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
    rgb = cv2.resize(rgb, (512, 512)).astype(np.float32) / 255.0
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    tensor = ((rgb - mean) / std).transpose(2, 0, 1)[None].astype(np.float32)
    session = _sem_session()
    logits = session.run(None, {session.get_inputs()[0].name: tensor})[0].astype(np.float32)
    seg = logits[0].argmax(0)
    ductile = float((seg == 0).mean() * 100)
    brittle = float((seg == 1).mean() * 100)
    label = "Ductile (Dimples)" if ductile >= brittle else "Brittle (Cleavages)"
    return {
        "ok": True,
        "label": label,
        "ductile_pct": round(ductile, 2),
        "brittle_pct": round(brittle, 2),
        "confidence_pct": round(max(ductile, brittle), 2),
        "file": path.name,
        "model": "U-Net ResNet50 (sem_classifier_final.pth, ONNX)",
    }


_FAISS_DB = None


def _load_faiss():
    global _FAISS_DB
    if _FAISS_DB is not None:
        return _FAISS_DB
    from langchain_community.embeddings.fastembed import FastEmbedEmbeddings
    from langchain_community.vectorstores import FAISS

    if not FAISS_DIR.exists():
        return None
    embeddings = FastEmbedEmbeddings(model_name="BAAI/bge-small-en-v1.5")
    _FAISS_DB = FAISS.load_local(str(FAISS_DIR), embeddings, allow_dangerous_deserialization=True)
    return _FAISS_DB


_STANDARD_CARDS = [
    {
        "source": "ISO 6507",
        "page": 1,
        "text": (
            "ISO 6507 is the Vickers hardness test. HV10 is Vickers hardness at a 10 kgf load. "
            "The 4Cr13 axle model on this desk uses Mean HV10."
        ),
    },
    {
        "source": "ISO 6506",
        "page": 1,
        "text": "ISO 6506 is the Brinell hardness test. Brinell is not the HV10 value used by the axle model.",
    },
    {
        "source": "ISO 6508",
        "page": 1,
        "text": "ISO 6508 is the Rockwell hardness test. Rockwell scales are a different method from Vickers HV10.",
    },
    {
        "source": "4Cr13 axle",
        "page": 1,
        "text": (
            "4Cr13 is stainless axle steel with about 0.4% carbon and 13% chromium. "
            "Hardened and tempered axles on this desk are typically about HV10 450–650. "
            "Ductile fracture shows dimples. Brittle fracture shows cleavage. "
            "Heat treatment sets the hardness. Brittleness is 100 minus ductility."
        ),
    },
    {
        "source": "Motor session",
        "page": 1,
        "text": (
            "A motor session is this plant's copper-winding temperature and shaft torque on the axle carrier. "
            "Windings above 120 °C are a thermal-stress flag. Peak torque is the mechanical load into the shaft."
        ),
    },
]


def search_iso_standards(query: str, top_k: int = 4) -> dict:
    """Search ISO hardness methods and the axle desk notes. Uses FAISS when the index is present."""
    db = None
    try:
        db = _load_faiss()
    except Exception:
        db = None
    if db is not None:
        hits = db.similarity_search_with_score(query, k=top_k)
        passages = []
        for doc, score in hits:
            passages.append({
                "source": Path(doc.metadata.get("source", "?")).name,
                "page": int(doc.metadata.get("page", 0)) + 1,
                "score": round(float(score), 3),
                "text": doc.page_content[:700],
            })
        return {"ok": True, "query": query, "passages": passages}

    tokens = re.findall(r"[a-z0-9]+", (query or "").lower())
    scored = []
    for card in _STANDARD_CARDS:
        blob = (card["source"] + " " + card["text"]).lower()
        score = sum(1 for tok in tokens if tok in blob)
        scored.append((score, card))
    scored.sort(key=lambda item: item[0], reverse=True)
    passages = []
    for score, card in scored[: max(1, int(top_k))]:
        passages.append({
            "source": card["source"],
            "page": card["page"],
            "score": int(score),
            "text": card["text"],
        })
    return {"ok": True, "query": query, "passages": passages, "index": "desk-standards"}


def assess_motor_session(profile_id: int | None = None) -> dict:
    """Summarise plant motor copper-winding temperature and shaft torque load."""
    if not MOTOR_SUMMARY.exists():
        return {"ok": False, "message": "Motor summaries missing. Expected data/motor/profile_summaries.csv"}

    df = pd.read_csv(MOTOR_SUMMARY)
    if profile_id is None:
        hottest = df.sort_values("winding_max_c", ascending=False).iloc[0]
        hardest = df.sort_values("torque_max_nm", ascending=False).iloc[0]
        return {
            "ok": True,
            "source": "plant motor session",
            "n_sessions": int(len(df)),
            "hottest_winding_session": _row(hottest),
            "highest_torque_session": _row(hardest),
            "hint": "Pass profile_id (e.g. 29) for one driving cycle, or leave empty for extremes.",
        }

    hit = df[df["profile_id"] == int(profile_id)]
    if hit.empty:
        return {"ok": False, "message": f"Unknown profile_id {profile_id}. Valid: {sorted(df.profile_id.tolist())[:12]}…"}
    row = _row(hit.iloc[0])
    row["interpretation"] = _motor_interp(row)
    return {"ok": True, "source": "plant motor session", **row}


def _row(s) -> dict:
    return {
        "profile_id": int(s["profile_id"]),
        "duration_min": float(s["duration_min"]),
        "speed_mean_rpm": float(s["speed_mean_rpm"]),
        "speed_max_rpm": float(s["speed_max_rpm"]),
        "torque_mean_nm": float(s["torque_mean_nm"]),
        "torque_max_nm": float(s["torque_max_nm"]),
        "winding_mean_c": float(s["winding_mean_c"]),
        "winding_max_c": float(s["winding_max_c"]),
        "pm_max_c": float(s["pm_max_c"]),
        "thermal_risk": float(s["thermal_risk"]),
        "shaft_load_risk": float(s["shaft_load_risk"]),
    }


def _motor_interp(row: dict) -> str:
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


from agent.knowledge_graph import query_knowledge_graph


def detect_conflict(axle: dict | None, sem: dict | None, threshold: float = 20.0) -> dict | None:
    """Flag when tabular axle model and SEM image disagree on brittle %."""
    if not (axle and axle.get("ok") and sem and sem.get("ok")):
        return None
    delta = abs(float(axle["brittle_pct"]) - float(sem["brittle_pct"]))
    if delta < threshold:
        return {
            "conflict": False,
            "delta_brittle_pct": round(delta, 2),
            "message": "Axle model and SEM surface agree on the dominant fracture mode.",
        }
    return {
        "conflict": True,
        "delta_brittle_pct": round(delta, 2),
        "axle_brittle_pct": axle["brittle_pct"],
        "sem_brittle_pct": sem["brittle_pct"],
        "message": (
            f"CONFLICT: axle model {axle['brittle_pct']}% brittle vs SEM {sem['brittle_pct']}% brittle "
            f"(Δ={delta:.1f} pp). Do not sign off — re-check heat treatment vs surface vs core."
        ),
    }


TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": "predict_axle_fracture",
            "description": "Predict ductile/brittle % of a hardened steel axle from Vickers HV10 and optional chemistry.",
            "parameters": {
                "type": "object",
                "properties": {
                    "mean_hv10": {"type": "number", "description": "Mean Vickers hardness HV10"},
                    "min_hv10": {"type": "number"},
                    "max_hv10": {"type": "number"},
                    "c_pct": {"type": "number"},
                    "cr_pct": {"type": "number"},
                    "avg_bending_force_n": {"type": "number"},
                    "die_casting": {"type": "string", "description": "Yes or No"},
                    "diameter": {"type": "string", "description": "8mm or 7.8mm"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "classify_sem_image",
            "description": "Classify an already-uploaded SEM fracture image. Use image_path exactly as provided in the system note.",
            "parameters": {
                "type": "object",
                "properties": {"image_path": {"type": "string"}},
                "required": ["image_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_iso_standards",
            "description": "Search ISO/DIN standards and materials textbooks (hardness, grain size, sample prep, SEM).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "top_k": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "assess_motor_session",
            "description": "Assess this plant's copper winding temperature and shaft torque for a motor session. Use profile_id if the user gave one (e.g. 29).",
            "parameters": {
                "type": "object",
                "properties": {"profile_id": {"type": "integer"}},
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_knowledge_graph",
            "description": "Query the semantic digital-twin graph (axle, HV10, ISO, SEM, motor windings, shaft load).",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string"},
                    "max_edges": {"type": "integer"},
                },
                "required": ["query"],
            },
        },
    },
]


DISPATCH = {
    "predict_axle_fracture": predict_axle_fracture,
    "classify_sem_image": classify_sem_image,
    "estimate_hv10_from_sem": estimate_hv10_from_sem,
    "search_iso_standards": search_iso_standards,
    "assess_motor_session": assess_motor_session,
    "query_knowledge_graph": query_knowledge_graph,
}


def run_tool(name: str, args: dict) -> dict:
    fn = DISPATCH.get(name)
    if not fn:
        return {"ok": False, "message": f"Unknown tool {name}"}
    try:
        return fn(**(args or {}))
    except TypeError as e:
        return {"ok": False, "message": f"Bad arguments for {name}: {e}"}
    except Exception as e:
        return {"ok": False, "message": f"{name} failed: {e}"}


def tools_as_json() -> str:
    return json.dumps(TOOL_SPECS, indent=2)
