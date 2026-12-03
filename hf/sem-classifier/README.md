---
title: SEM Fracture Surface Classifier
emoji: 🔬
colorFrom: green
colorTo: red
sdk: gradio
sdk_version: 5.49.1
python_version: '3.12'
app_file: app.py
pinned: false
license: mit
short_description: SEM fracture surface - ductile dimples vs brittle cleavage
---

# SEM Fracture Surface Classifier

Streamlit app (apps/image_classifier_app.py). Upload a scanning electron microscope image (.tif, .tiff, .png, .jpg, .bmp) or click a demo sample. A U-Net with a ResNet50 encoder labels every pixel as ductile (dimples) or brittle (cleavages) at 512 × 512; the result is the pixel share of each class, and brittleness is 100 minus ductility. The weights are sem_classifier_final.pth, exported to ONNX and run on CPU.
