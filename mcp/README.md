# Materials desk MCP server

Stdio MCP server for the case desk that is already running. It does not replace the Streamlit app. A client such as Cursor or Claude launches the process and calls the tools over stdin/stdout.

The tools are the operations those deployments already support: service inventory, HTTP and Grafana synthetic health, hardness-only HV10 inference, standards retrieval (`POST /rag/ask` on the Hugging Face Space), SEM ONNX inference when you point at a local weights file, motor-session evaluation, the knowledge graph, a critic, and a read-only description of the n8n workflow.

Grafana results are Synthetic Monitoring HTTP checks. This server does not report virtual-machine CPU or Kubernetes pod counts, and it does not execute n8n. No API keys belong in the repository. Standards retrieval uses the key already configured on the Space. A Grafana token, if you have one, is read from `~/.config/materials-grafana-cloud.token` and is never written into tool output. `GROQ_API_KEY` is not required here.

## Run locally

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r mcp/requirements.txt
```

The client starts the server. To smoke-test a tool without a client:

```bash
.venv/bin/python -c 'import importlib.util; spec = importlib.util.spec_from_file_location("materials_mcp", "mcp/server.py"); mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); print(mod.predict_axle_fracture(520))'
```

HV10 520 on the hardness-only model is about 48% ductile and 52% brittle. That model is not the notebook model (the notebook model needs bending force).

SEM pixel inference needs the ONNX file outside git (it is about 129MB) and optional packages that are not in `mcp/requirements.txt`:

```bash
pip install onnxruntime numpy opencv-python-headless pillow
export SEM_ONNX_PATH=/absolute/path/to/sem_unet.onnx
```

## Cursor or Claude

Use the absolute path to this checkout. The same `mcpServers` block works in Cursor (`~/.cursor/mcp.json`) and Claude Desktop (`~/Library/Application Support/Claude/claude_desktop_config.json` on macOS).

```json
{
  "mcpServers": {
    "materials-intelligence": {
      "command": "/ABSOLUTE/PATH/TO/Agentic-AI__Materials-Intelligence-MI-/.venv/bin/python",
      "args": [
        "/ABSOLUTE/PATH/TO/Agentic-AI__Materials-Intelligence-MI-/mcp/server.py"
      ]
    }
  }
}
```

To score SEM images, add an `env` object with `SEM_ONNX_PATH` set to the local ONNX file. Do not put a Grafana token or a Groq key in this file.

## Tools

| Tool | What it calls |
|---|---|
| `list_deployed_services` | Public URLs of the Spaces, GitHub Pages apps, Grafana boards, n8n canvas, and the hardness-only model |
| `probe_service_health` | HTTP status of those URLs, and Grafana `probe_success` when the token file is present |
| `predict_axle_fracture` | Hardness-only HV10 inference |
| `search_standards` | `POST /rag/ask` on the case desk, or the local FAISS index if that call fails and the index libraries are installed |
| `classify_sem` | Local ONNX U-Net when `SEM_ONNX_PATH` points at the weights |
| `assess_motor_session` | `data/motor/profile_summaries.csv` |
| `query_knowledge_graph` | `agent/knowledge_graph.py` |
| `critic` | ISO 6507 Vickers, ISO 6506 Brinell, ISO 6508 Rockwell, and axle-vs-SEM brittle disagreement |
| `describe_n8n_workflow` | Node count in `n8n/plant-workflow.json` and the public canvas URL |
