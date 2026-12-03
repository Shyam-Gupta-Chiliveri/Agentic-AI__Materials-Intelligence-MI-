# Hugging Face Spaces

The Agentic AI desk and the SEM classifier run on Hugging Face Spaces:

| Space | Page | App host |
|---|---|---|
| Materials Intelligence (Agentic AI desk) | [huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence](https://huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence) | [shyam-sunder-chiliveri-materials-intelligence.hf.space](https://shyam-sunder-chiliveri-materials-intelligence.hf.space) |
| SEM Fracture Surface Classifier | [huggingface.co/spaces/Shyam-sunder-Chiliveri/sem-classifier](https://huggingface.co/spaces/Shyam-sunder-Chiliveri/sem-classifier) | [shyam-sunder-chiliveri-sem-classifier.hf.space](https://shyam-sunder-chiliveri-sem-classifier.hf.space) |

Each Space runs the original Streamlit app through a ZeroGPU launcher. The Space is declared as a Gradio Space (`sdk: gradio` in the `README.md` front matter) so it can use ZeroGPU. `app.py` registers one `@spaces.GPU` function, which ZeroGPU needs before it boots a Space, reports startup, and then hands the Space port to `streamlit run`. Inference runs on CPU.

## What is in this folder

- `materials-intelligence/`: `app.py` (launcher), `README.md` (Space front matter), `requirements.txt`, `.streamlit/config.toml`, and the files that differ from the repository root: `apps/agentic_materials_app.py`, `agent/orchestrator.py`, `agent/tools.py`, `agent/knowledge_graph.py`. The other `agent/` modules and `data/motor/profile_summaries.csv` are the same as in the repository root.
- `sem-classifier/`: `app.py` (launcher), `README.md` (Space front matter), `requirements.txt`, `.streamlit/config.toml`, and `apps/image_classifier_app.py`.

## Not stored here

The U-Net ONNX model (`sem_output/models/sem_unet.onnx`), the FAISS index (`faiss_index_local/`), and the two SEM sample images are hosted on the Spaces (Git LFS). Clone a Space to get them:

```bash
git clone https://huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence
git clone https://huggingface.co/spaces/Shyam-sunder-Chiliveri/sem-classifier
```

The desk reads `GROQ_API_KEY` from the environment (a Space secret); no key is stored in any file.
