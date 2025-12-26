# smartWareHouse

SmartWarehouse AI combines a FastAPI backend with a Next.js frontend to automate
warehouse gate decisions. The agent and chatbot run on a local LLM via Ollama.
Gemini is used ONLY for OCR in the vision pipeline.

## Requirements
- Python 3.11+ (venv)
- Node.js 18+ (frontend)
- MySQL running locally
- Ollama installed with a local model (llama3)

## Environment
Create a `.env` file at the project root:
```
GEMINI_API_KEY=your_gemini_key_for_ocr_only
DB_HOST=localhost
DB_USER=root
DB_PASSWORD=
DB_NAME=smart_warehouse
OLLAMA_HOST=http://localhost:11434
LLM_CHAT_MODEL=llama3
LLM_AGENT_MODEL=llama3
LLM_TEMPERATURE=0.2
```

## Install (backend)
```
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -c "from src.database import init_db; init_db()"
```

## Install (frontend)
```
cd frontend
npm install
```

## Ollama setup
```
ollama serve
ollama pull llama3
ollama run llama3 "hello"
```

## Run
Backend:
```
python main.py
```

Frontend:
```
cd frontend
npm run dev
```

## Health check
```
GET http://127.0.0.1:8000/health
```

## RAG data
Documents live under `data/`. To rebuild the vector store:
```
python src/rag_engine.py
```

## Notes
- Chatbot and agent do NOT call any external LLM API.
- OCR in `src/vision.py` still uses Gemini.
