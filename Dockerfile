FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p /app/data/uploads

ENV APP_HOST=0.0.0.0
ENV APP_PORT=5000
ENV FLASK_DEBUG=0
ENV UPLOAD_DIR=/app/data/uploads
ENV DB_PATH=/app/data/documents.db

EXPOSE 5000

CMD ["python", "app.py"]
