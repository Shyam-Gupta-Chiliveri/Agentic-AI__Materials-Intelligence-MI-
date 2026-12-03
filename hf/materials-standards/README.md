---
title: Materials Standards
emoji: 📐
colorFrom: gray
colorTo: indigo
sdk: static
app_file: index.html
pinned: false
license: mit
short_description: Ask the laboratory standards (ISO/DIN, hardness)
---

# Standards desk

Ask the laboratory standards: ISO and DIN standards, metallographic preparation, hardness testing (ISO 6507 Vickers, ISO 6506 Brinell, ISO 6508 Rockwell), and material properties.

This page is static. Each question is sent to the standards desk on the [Materials Intelligence Space](https://huggingface.co/spaces/Shyam-sunder-Chiliveri/materials-intelligence) (`/rag/ask`), which searches a FAISS index of 48 textbooks and standards (3,713 passages) and writes the answer with Groq. The answer lists the textbook pages it used. If that Space is asleep, the page waits while it starts.

This is a study aid, not a controlled copy of any standard.
