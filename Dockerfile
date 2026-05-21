FROM python:3.11-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

ENV CHROMA_PERSIST_DIRECTORY=./chroma_db

ARG OPENAI_API_KEY
RUN OPENAI_API_KEY=${OPENAI_API_KEY} python -m src.rag.ingest

EXPOSE 8000

CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
