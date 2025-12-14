# syntax=docker/dockerfile:1

# 1. Use explicit slim image (Bookworm is the current stable Debian)
FROM python:3.10-slim-bookworm

# 2. Set environment variables
# Prevents Python from writing pyc files to disc
ENV PYTHONDONTWRITEBYTECODE=1 
# Prevents Python from buffering stdout and stderr (faster logs)
ENV PYTHONUNBUFFERED=1 

WORKDIR /app

# 3. Install system dependencies with cache mounting
# Docker v28 can cache apt packages to speed up future builds
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt,sharing=locked \
    apt-get update && apt-get install -y --no-install-recommends \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    ffmpeg

# 4. Create a non-root user for security
RUN groupadd -r appuser && useradd -r -g appuser appuser

# 5. Install Python dependencies with cache mounting
COPY requirements.txt .
# The --mount=type=cache speeds up pip installs by caching downloaded wheels
RUN --mount=type=cache,target=/root/.cache/pip \
    pip install --no-cache-dir -r requirements.txt

# 6. Copy application code and set ownership
COPY --chown=appuser:appuser app ./app

# 7. Switch to non-root user
USER appuser

# 8. Run the application
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]


