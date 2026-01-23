#!/bin/bash

# 1. Setup Environment
echo "Creating Debug Venv..."
python3 -m venv venv_debug
source venv_debug/bin/activate

echo "Installing Dependencies..."
pip install fastapi uvicorn requests python-multipart numpy opencv-python-headless sqlalchemy boto3 types-requests pydantic

# 2. Start Server
echo "Starting Server..."
export R2_ACCOUNT_ID="dummy"
export R2_ACCESS_KEY_ID="dummy"
export R2_SECRET_ACCESS_KEY="dummy"
export R2_BUCKET_NAME="dummy"
export R2_PUBLIC_URL="http://localhost:8000/static" # Force fallback to use local static
# We need to ensure storage.py uses fallback if R2 env vars are present but client fails, 
# or we just rely on the fallback logic I added.

nohup uvicorn app.main:app --port 8001 > server.log 2>&1 &
SERVER_PID=$!
echo "Server PID: $SERVER_PID"

# Wait for server
sleep 5

# 3. Run Test
echo "Running Reproduction Script..."
cat << 'EOF' > debug_script.py
import requests, base64, time, json, os
import cv2
import numpy as np

# Create a simple red image
img = np.zeros((100, 100, 3), dtype=np.uint8)
img[:] = [0, 0, 255] # Red (BGR)
success, buf = cv2.imencode('.jpg', img)
b64_data = base64.b64encode(buf).decode('utf-8')

print(f"Sending Image. Length: {len(b64_data)}")

try:
    res = requests.post("http://localhost:8001/submit_job", json={"input_data": b64_data, "is_url": False})
    print(f"Submit Response: {res.text}")
    if res.status_code != 200: exit(1)
    
    job_id = res.json()["job_id"]
    print(f"Job ID: {job_id}")
    
    for i in range(10):
        time.sleep(1)
        r = requests.get(f"http://localhost:8001/status/{job_id}")
        s = r.json()
        print(f"Status: {s['status']}")
        if s['status'] == 'completed':
            print("Result:", json.dumps(s['result'], indent=2))
            break
        if s['status'] == 'failed':
            print("Failed:", s.get('error'))
            break
except Exception as e:
    print(f"Error: {e}")

EOF

python debug_script.py

# 4. Stop Server & Show Logs
kill $SERVER_PID
echo "---------------- SERVER LOGS ----------------"
cat server.log
