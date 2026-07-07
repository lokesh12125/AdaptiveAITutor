# 🎓 ExplainGrade-AI
### Advanced LLM-Based Descriptive Answer Evaluation System

![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.110-green)
![Streamlit](https://img.shields.io/badge/Streamlit-1.32-red)
![License](https://img.shields.io/badge/License-MIT-yellow)

---

## 📌 Overview

ExplainGrade-AI is a production-ready academic system that evaluates descriptive answers
using a hybrid AI pipeline:

| Component | Technology |
|-----------|-----------|
| Embeddings | `all-MiniLM-L6-v2` (sentence-transformers) |
| Semantic Similarity | Cosine similarity |
| Vector Retrieval | FAISS |
| LLM Evaluation | OpenAI GPT-3.5 / rule-based fallback |
| Hybrid Score | 40% similarity + 60% LLM |
| Backend | FastAPI |
| Frontend | Streamlit |

---

## 📁 Project Structure

```
ExplainGrade-AI/
│
├── app/
│   ├── main.py           # FastAPI REST API
│   ├── evaluator.py      # Orchestration pipeline
│   ├── llm_module.py     # LLM evaluation (OpenAI / fallback)
│   ├── embedding.py      # Sentence-transformer embeddings
│   ├── similarity.py     # Cosine similarity + FAISS index
│   ├── scoring.py        # Hybrid scoring engine
│   └── feedback.py       # Structured feedback generator
│
├── frontend/
│   └── streamlit_app.py  # Interactive web UI
│
├── data/
│   └── dataset.json      # 15 sample Q&A records
│
├── experiments/
│   ├── evaluation_metrics.py  # MAE, RMSE, Pearson
│   └── plots.py               # Matplotlib/Seaborn visualizations
│
├── utils/
│   └── preprocessing.py  # Tokenization, lemmatization, stopwords
│
├── requirements.txt
└── README.md
```

---

## ⚙️ Setup Instructions

### 1. Clone / unzip the project
```bash
cd ExplainGrade-AI
```

### 2. Create virtual environment (recommended)
```bash
python -m venv venv
source venv/bin/activate        # Linux/Mac
venv\Scripts\activate           # Windows
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### OCR system dependencies
PDF OCR needs Tesseract and Poppler installed on your machine:
```bash
brew install tesseract poppler
```

### 4. Download NLP models
```bash
python -m spacy download en_core_web_sm
python -c "import nltk; nltk.download('punkt'); nltk.download('stopwords'); nltk.download('wordnet')"
```

### 5. (Optional) Set OpenAI API key
```bash
export OPENAI_API_KEY=sk-your-key-here   # Linux/Mac
set OPENAI_API_KEY=sk-your-key-here      # Windows
```

> Without an API key, the system automatically uses a **rule-based fallback** evaluator.

---

## 🚀 Running the Application

### Option A: Streamlit UI (Recommended for Demo)
```bash
streamlit run frontend/streamlit_app.py
```
Open: http://localhost:8501

### Option B: FastAPI Backend
```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
- Swagger docs: http://localhost:8000/docs
- ReDoc:        http://localhost:8000/redoc

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/` | Health check |
| POST | `/evaluate` | Evaluate single plain-text answer |
| POST | `/evaluate/text` | Evaluate single plain-text answer |
| POST | `/evaluate/file` | OCR uploaded PDF/image and evaluate extracted answer text |
| POST | `/evaluate/batch` | Batch evaluation |
| POST | `/ocr/extract` | Extract text from PDF/image upload and split Q1/Q2 answers |
| POST | `/teacher-documents/upload` | Upload teacher/reference document into FAISS |
| POST | `/rag/retrieve` | Retrieve relevant teacher-reference chunks |
| GET | `/rag/status` | Show current RAG index status |
| DELETE | `/rag/reset` | Clear the RAG index |
| GET | `/dataset` | Get sample dataset |
| GET | `/dataset/evaluate` | Run evaluation on dataset |

### Example API Call
```bash
curl -X POST http://localhost:8000/evaluate \
  -H "Content-Type: application/json" \
  -d '{
    "question": "What is photosynthesis?",
    "model_answer": "Photosynthesis converts sunlight into glucose using CO2 and water in chloroplasts.",
    "student_answer": "Plants make food using sunlight and release oxygen.",
    "rubric": "- Mentions sunlight\n- Mentions carbon dioxide and water\n- Explains glucose production\n- Mentions oxygen release"
  }'
```

### File Evaluation
```bash
curl -X POST http://localhost:8000/evaluate/file \
  -F "file=@answer_sheet.pdf" \
  -F "question=What is photosynthesis?" \
  -F "model_answer=Photosynthesis converts sunlight into glucose using CO2 and water in chloroplasts." \
  -F "rubric=- Mentions sunlight\n- Mentions CO2 and water\n- Explains glucose production"
```

---

## 🧮 Scoring Formula

```
Final Score = (0.4 × Similarity Score) + (0.6 × LLM Score)

Where:
  Similarity Score = cosine_similarity(model_emb, student_emb) × 10
  LLM Score        = OpenAI structured evaluation (0–10)
```

### Grade Mapping
| Score | Grade |
|-------|-------|
| 9–10  | A+    |
| 8–9   | A     |
| 7–8   | B     |
| 6–7   | C     |
| 5–6   | D     |
| < 5   | F     |

---

## 📊 Experimental Results

Run batch evaluation from the Streamlit UI or API to generate:
- Score distribution histograms
- Similarity vs LLM score scatter plots
- Predicted vs ground truth comparison
- Keyword baseline vs hybrid system comparison

---

## 💡 Example Input

```json
{
  "question": "What is Newton's Second Law of Motion?",
  "model_answer": "Newton's Second Law states that F=ma. The acceleration of an object is directly proportional to net force and inversely proportional to mass.",
  "student_answer": "Newton's second law says force equals mass times acceleration."
}
```

### Expected Output
```json
{
  "scores": {
    "similarity_score": 6.8,
    "llm_score": 5.5,
    "final_score": 6.02,
    "grade": "C"
  },
  "feedback": {
    "summary": "Decent attempt. Your answer shows partial understanding...",
    "missing_concepts": ["directly proportional", "inversely proportional"],
    "strengths": ["Correctly stated F=ma"],
    "improvement_tips": ["Include the proportionality relationship explicitly."]
  }
}
```

---

## 📦 Dataset

The built-in dataset (`data/dataset.json`) contains 15 manually crafted records across subjects:
- Biology (Photosynthesis, Osmosis, DNA, Mitochondria)
- Physics (Newton's Laws, Ohm's Law)
- Computer Science (Machine Learning, RAM/ROM, Recursion)
- Economics (Supply & Demand)
- Environment (Greenhouse Effect)

---

## 🔧 Technologies Used

- **FastAPI** — high-performance async REST API
- **Streamlit** — rapid frontend for demo
- **sentence-transformers** — state-of-the-art text embeddings
- **FAISS** — efficient vector similarity search
- **OpenAI API** — LLM-based structured evaluation
- **NLTK / spaCy** — NLP preprocessing
- **scikit-learn** — cosine similarity, evaluation metrics
- **matplotlib / seaborn** — publication-quality plots

---

## 📄 License

MIT License — free to use for academic and research purposes.
