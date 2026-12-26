# About OncoVision AI

## What is OncoVision AI?
OncoVision AI is a research prototype that classifies lung and colon histopathology images. It also has an assistant that answers questions from a collection of medical texts.

It is not clinically validated and has no regulatory approval. It must not be used for diagnosis or treatment decisions. A qualified pathologist has to examine the tissue.

## Who developed it?
OncoVision AI was designed and developed by Md. Mahfujur Rahman, a Machine Learning Engineer.

It builds on his peer-reviewed conference paper "Polyarchitectural Deep Ensemble with Multimodal Feature Fusion for Histopathological Stratification of Colon and Lung Cancer" (IEEE ICCIT 2025, DOI: 10.1109/ICCIT68739.2025.11491066).

## What can it do?
- Classify an uploaded image of H&E stained tissue into one of five classes.
- Show the confidence score and how far the models agree.
- Keep a history of earlier predictions and export reports as PDF or CSV.
- Answer questions about histopathology, with the sources it used.

## Which classes does it know?
- Lung adenocarcinoma
- Lung squamous cell carcinoma
- Benign lung tissue
- Colon adenocarcinoma
- Benign colonic tissue

It knows no other tissue or disease.

## Which models does it use?
A weighted ensemble combines three TensorFlow Lite models:
- MobileNetV2
- DenseNet121
- A feature-fusion model of EfficientNetV2B0 and ResNet50

The public demo can run with fewer than three models. Each result lists the models that took part.

## What do the scores mean?
- **Confidence:** the score of the ensemble for the predicted class. It is not the chance that a patient has the disease, and a high score can still be wrong.
- **Agreement:** the share of the participating models that chose the same class.

## How accurate is it?
No accuracy figure is given for OncoVision AI, because it has not been tested on an independent dataset.

## What are its limits?
- It was built for the five classes of the LC25000 dataset.
- It does not reliably reject images that are not tissue.
- The assistant sees only the result of the classifier, not the image.

## How is it built?
- **Backend:** FastAPI, SQLAlchemy, PostgreSQL with pgvector, TensorFlow Lite
- **Assistant:** retrieval-augmented generation with Google Gemini
- **Frontend:** React, TypeScript, Vite, Tailwind CSS
- **Hosting:** Docker, Render and Netlify
