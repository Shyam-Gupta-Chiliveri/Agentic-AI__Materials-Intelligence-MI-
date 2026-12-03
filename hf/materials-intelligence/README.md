---
title: Materials Intelligence
emoji: 🔬
colorFrom: red
colorTo: indigo
sdk: gradio
sdk_version: 5.49.1
python_version: '3.12'
app_file: app.py
pinned: false
license: mit
short_description: 4Cr13 axle desk for HV10, SEM, ISO, and motor load
---

# Materials Intelligence

Agentic materials desk for a hardened 4Cr13 axle.

Streamlit desk (apps/agentic_materials_app.py). Ask about fracture risk, upload an SEM micrograph in the sidebar, pick a plant motor session, and each answer draws the knowledge graph and the digital twin map before the written answer. The hardness-only model uses Mean HV10. Brittleness is 100 minus ductility. ISO 6507 is Vickers, ISO 6506 is Brinell, and ISO 6508 is Rockwell.
