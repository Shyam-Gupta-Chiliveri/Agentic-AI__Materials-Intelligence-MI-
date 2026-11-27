# n8n plant workflow

The entity-and-link map of the materials intelligence plant. Each node is one part of the plant. Each connection is the link to the next part.

Public form: https://n8n.138.2.179.154.sslip.io/form/plant-workflow

## What the canvas shows

The upper fan is how the plant was built. It does not start from a question.

- Axle tests → EDA → HV10 model
- SEM images → U-Net → Microscope
- Textbooks → Passages → Standards library
- Knowledge graph → Case team → Critic
- SAP plan → Release gate → Quality build
- Heat routes → WI-HT gate → Cortex build
- SAST → Security build

Microscope, the standards library, the case team, the critic, the HV10 model, quality, Cortex, and security meet at Prometheus. The plant board is the last node. Prometheus watches the case desk, the microscope, and the standards desk. The Grafana board is that plant board.

The lower line answers one question: standards, the case desk, the axle desk, SAP quality, Snowflake Cortex, and the security toolchain.

The knowledge graph node is the 4Cr13 fact chain (steel, HV10, ISO 6507, fracture, heat treatment). The other chains are the other entities in the same plant.

## Import

From an n8n instance:

```bash
n8n import:workflow --input=n8n/plant-workflow.json
```

`plant-workflow.json` is the live workflow with instance ids, credentials, and execution history removed. The live sites it calls are the public desks listed in the repository README.
