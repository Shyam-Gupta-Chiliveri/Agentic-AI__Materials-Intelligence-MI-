# Hugging Face Spaces

The Agentic AI desk, the SEM classifier and the standards desk (RAG) run on Hugging Face Spaces:

| Space | Page | App host |
|---|---|---|
| Materials Intelligence (Agentic AI desk) | [huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence](https://huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence) | [shyam-sunder-chiliveri-materials-intelligence.hf.space](https://shyam-sunder-chiliveri-materials-intelligence.hf.space) |
| SEM Fracture Surface Classifier | [huggingface.co/spaces/Shyam-sunder-Chiliveri/sem-classifier](https://huggingface.co/spaces/Shyam-sunder-Chiliveri/sem-classifier) | [shyam-sunder-chiliveri-sem-classifier.hf.space](https://shyam-sunder-chiliveri-sem-classifier.hf.space) |
| Materials Standards (standards desk, RAG) | [huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-standards](https://huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-standards) | [shyam-sunder-chiliveri-materials-standards.static.hf.space](https://shyam-sunder-chiliveri-materials-standards.static.hf.space) |

The Agentic AI desk and the SEM classifier run the original Streamlit app through a ZeroGPU launcher. Each is declared as a Gradio Space (`sdk: gradio` in the `README.md` front matter) so it can use ZeroGPU. `app.py` registers one `@spaces.GPU` function, which ZeroGPU needs before it boots a Space, and reports startup. On the SEM classifier it then hands the Space port to `streamlit run`. Inference runs on CPU.

On the Agentic AI Space, `app.py` starts Streamlit on an internal port and the standards server (`apps/rag_server.py`) on another, and `space_proxy.py` serves the Space port: `/rag/ask` and `/rag/health` go to the standards server, everything else (including the Streamlit websocket) goes to Streamlit. The standards server keeps the original retrieval (every textbook in the FAISS index is opened, 22,000-character excerpt budget) and the original Groq prompt and model.

The standards desk Space is static (`sdk: static`): the original page (`index.html`, `styles.css`, `app.js`), which posts each question to `https://shyam-sunder-chiliveri-materials-intelligence.hf.space/rag/ask`. If that Space is asleep, the page shows the loading state and retries until it is up.

## What is in this folder

- `materials-intelligence/`: `app.py` (launcher), `space_proxy.py` (port 7860 router), `README.md` (Space front matter), `requirements.txt`, `.streamlit/config.toml`, `apps/rag_server.py` (standards server), and the files that differ from the repository root: `apps/agentic_materials_app.py`, `agent/orchestrator.py`, `agent/tools.py`, `agent/knowledge_graph.py`. The other `agent/` modules and `data/motor/profile_summaries.csv` are the same as in the repository root.
- `sem-classifier/`: `app.py` (launcher), `README.md` (Space front matter), `requirements.txt`, `.streamlit/config.toml`, and `apps/image_classifier_app.py`.
- `materials-standards/`: the static standards desk page and its Space front matter.

## Not stored here

The U-Net ONNX model (`sem_output/models/sem_unet.onnx`), the FAISS index (`faiss_index_local/`), and the two SEM sample images are hosted on the Spaces (Git LFS). Clone a Space to get them:

```bash
git clone https://huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence
git clone https://huggingface.co/spaces/Shyam-sunder-Chiliveri/sem-classifier
```

The desk reads `GROQ_API_KEY` from the environment (a Space secret); no key is stored in any file.
