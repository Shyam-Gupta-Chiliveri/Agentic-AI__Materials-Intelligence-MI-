# Agentic AI — Materials Intelligence

A case desk for materials science. Bring a defect, a fracture, a failed part, or a property you need predicted, and the desk works that case through to a decision: what kind of failure this is, which process step is driving it, and what to verify next.

It covers materials problems, not one question type. Surface defects, fracture mode, heat treatment, hardness, and property prediction sit on the same case. Standards, the process graph, the prediction model, and the microscope image are read together. If two signals disagree, the case says so, then still closes with a recommendation an engineer can use.

This repository runs that desk on hardened axle steel: HV10, ductile and brittle share, SEM fracture surfaces, and the plant motor session.

**Live demos**

| App | URL |
|---|---|
| Agentic AI | [https://shyam-sunder-chiliveri-materials-intelligence.hf.space](https://shyam-sunder-chiliveri-materials-intelligence.hf.space) |
| SEM classifier | [https://shyam-sunder-chiliveri-sem-classifier.hf.space](https://shyam-sunder-chiliveri-sem-classifier.hf.space) |
| RAG | [https://shyam-sunder-chiliveri-materials-standards.static.hf.space](https://shyam-sunder-chiliveri-materials-standards.static.hf.space) |
| Grafana board | [https://braveplateau1456.grafana.net/public-dashboards/8c4f4dcd20e6413d853695ce83fe5345](https://braveplateau1456.grafana.net/public-dashboards/8c4f4dcd20e6413d853695ce83fe5345) |
| Kubernetes monitoring | [https://braveplateau1456.grafana.net/public-dashboards/6179a4a3f5904d0290cab034f057fb56](https://braveplateau1456.grafana.net/public-dashboards/6179a4a3f5904d0290cab034f057fb56) |
| n8n plant workflow | [https://n8n-production-9be6e9f7.up.railway.app/workflow/MrNM1LaRA2jejZy7](https://n8n-production-9be6e9f7.up.railway.app/workflow/MrNM1LaRA2jejZy7) |
| MCP server | [https://github.com/Shyam-Gupta-Chiliveri/Materials-Intelligence-MCP](https://github.com/Shyam-Gupta-Chiliveri/Materials-Intelligence-MCP) |

**Phases 1–4** (EDA, machine learning, SEM U-Net, RAG) are in a separate repository:

[AI-based material analysis system with multimodal learning](https://github.com/Shyam-Gupta-Chiliveri/AI-based-material-analysis-system-with-multimodal-learning)

The Agentic AI desk, the SEM classifier and the standards desk (RAG) are hosted on Hugging Face Spaces. The standards desk page is a static Space; its questions are answered by the standards server on the Agentic AI Space (`/rag/ask`). The rest of the platform stays on Oracle Cloud Always Free (Frankfurt).

## How a case is closed

1. A defect, fracture, or property question is sent only to the specialists that case needs.
2. Each specialist returns a result the case can stand on: the relevant standard, the heat-treatment path, ductile and brittle share, the SEM split, an HV10 band, and the motor session.
3. Those results are written as one engineering answer: what is happening, why the process produced it, and the next check. Higher tempering temperature lowers hardness and raises ductility; the case follows that, it does not invent a second story.

## Specialists on the case

| Specialist | What it settles |
|---|---|
| Standards | The ISO/DIN clause that governs the question |
| Knowledge | Heat treatment, hardness, fracture mode, and SEM, linked as one process |
| Fracture | Ductile % and brittle % from HV10 |
| Vision | Ductile versus brittle area on the SEM image, then an HV10 band from that split |
| Twin | Whether this plant motor session is inside its normal window |
| Critic | A clear flag when the axle model and the SEM do not agree |

## Orchestration

LangGraph on LangChain. The specialists are the same.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-agent.txt
# put GROQ_API_KEY in .env — never commit that file
streamlit run apps/agentic_materials_app.py --server.port 8505
```

```bash
PYTHONPATH=. pytest -q
```

## Deploy

See [DEPLOY.md](DEPLOY.md). Production path: Docker image → ECR → ECS Fargate + ALB + Secrets Manager.

```bash
docker build --platform linux/amd64 -t materials-agent .
docker run -p 8080:8080 --env-file .env materials-agent
```

Model weights (`models/*.pkl`, `sem_output/models/sem_classifier_final.pth`) stay out of git because of size. The running AWS image already includes them. Place the same files locally before a Docker build.

## Layout

```
agent/          router, specialists, tools, knowledge graph
apps/           Streamlit app
tests/          pytest
deploy/aws/     CloudFormation + deploy script
faiss_index_local/   standards index
data/motor/     plant motor session summaries
n8n/            plant workflow (entities and links)
```


## Platform (Terraform + Kubernetes)

The three apps run on **k3s** with Prometheus and Grafana. IaC lives in [`deploy/platform`](deploy/platform).

## n8n workflow

The plant, as entities and links, is in [`n8n/plant-workflow.json`](n8n/plant-workflow.json). Import that file into n8n. The build canvas, starting at Build, is [the plant workflow](https://n8n-production-9be6e9f7.up.railway.app/workflow/MrNM1LaRA2jejZy7). The execution log on that canvas lists each step as the node runs. See [`n8n/README.md`](n8n/README.md).
