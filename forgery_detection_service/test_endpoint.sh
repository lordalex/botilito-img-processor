#!/bin/bash

# Activate virtual environment
source test_venv_check/bin/activate

# Generate the test image
python create_test_image.py

# Base64 encode the image
IMAGE_B64=$(base64 -i test_image.jpg)

# Create the JSON payload
JSON_PAYLOAD="{\"image\": \"$IMAGE_B64\"}"

# Send the request to the server
curl -v -X POST -H "Content-Type: application/json" -d "$JSON_PAYLOAD" http://localhost:8000/detect
