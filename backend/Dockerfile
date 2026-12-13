# AaharSetu API, with P2's voice and P4's rules folders. Build from the REPO ROOT:
#   docker build -f backend/Dockerfile -t aaharsetu-api .
#   docker run -p 8000:8000 --env-file backend/.env aaharsetu-api
# On Render: New > Web Service > this repo, Runtime "Docker", Dockerfile path "backend/Dockerfile",
# Docker build context "." ; add SARVAM_API_KEY and GEMINI_API_KEY as environment variables.
FROM python:3.12-slim

# ffmpeg: P2's speech-to-text converts the phone's audio with it
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend backend
COPY person2_ai person2_ai
COPY person4_compliance person4_compliance

WORKDIR /app/backend
# The SQLite file lives inside the container and is re-seeded on every start: fine for a demo,
# and POST /dev/reset works too. DEV_ROUTES=0 hides /dev/* once the demo is over.
ENV DEV_ROUTES=1 PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
