FROM python:3.10-slim

# Install system dependencies for OpenCV & YOLO
# 'libgl1' replaces 'libgl1-mesa-glx' in newer Debian versions
RUN apt-get update && apt-get install -y \
    libgl1 \
    libglib2.0-0 \
    wget \
    gnupg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

CMD ["sh", "-c", "python3 -m app.migrate_db && uvicorn app.main:app --host 0.0.0.0 --port 8000"]
