#!/bin/bash
source test_venv_check/bin/activate
echo "Starting Local Server on port 8000..."
uvicorn app.main:app --reload --port 8000
