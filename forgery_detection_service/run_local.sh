#!/bin/bash
source venv/bin/activate
echo "Starting Local Server on port 8000..."
uvicorn app.main:app --reload --port 8000
