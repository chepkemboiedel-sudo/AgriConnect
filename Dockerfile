# AgriConnect AI — container image for any Docker host
# (Hugging Face Spaces, Fly.io, Google Cloud Run, Railway, Render, ...).
FROM python:3.12-slim

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY agriconnect ./agriconnect

# The app seeds the sample database on first startup, so no build-time seed is
# needed. It reads GEMINI_API_KEY (or OPENAI_API_KEY) from the environment;
# with no key it still runs fully offline.
EXPOSE 8000
CMD ["sh", "-c", "uvicorn agriconnect.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
