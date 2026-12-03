# n8n plant workflow

Open the build canvas. It starts at Build, not at a question.

https://github.com/Shyam-Gupta-Chiliveri/Agentic-AI__Materials-Intelligence-MI-/blob/main/n8n/plant-workflow.json

Each node is one part of the materials intelligence plant. Each connection is the link to the next part.

## What the canvas shows

The upper fan is how the plant was built.

- Build → Build order
- Axle tests → EDA → HV10 model
- SEM images → U-Net → Microscope
- Textbooks → Passages → Standards library
- Knowledge graph → Case team → Critic
- SAP plan → Release gate → Quality build
- Heat routes → WI-HT gate → Cortex build
- SAST → Security build

Microscope, the standards library, the case team, the critic, the HV10 model, quality, Cortex, and security meet at Prometheus. The plant board is the last node.

The knowledge graph node is the 4Cr13 fact chain. The other chains are the other entities in the same plant.

## Import

```bash
n8n import:workflow --input=n8n/plant-workflow.json
```

`plant-workflow.json` is that same canvas, with instance ids, credentials, and execution history removed.

## Execution log

The right-hand log on the live canvas follows the nodes that are running. Each line is that step: running, then available, with the explanation of the node. The script is [`plant-log.js`](plant-log.js).
