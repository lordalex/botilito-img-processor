# API Testing Guide

This guide provides comprehensive instructions for testing the Forgery Detection Service API.

## Testing Methods

There are two ways to run tests:

1. **Inside Docker (Recommended)** - Tests run in the same network as services
2. **Outside Docker** - Tests run from your host machine

## Quick Start (Docker - Recommended)

### Run Tests Inside Docker Compose

```bash
# Run full test suite inside Docker
./docker_test.sh

# Or using docker-compose directly
docker-compose --profile test run --rm tester
```

This will:
- Start the forgery-detector and database services
- Wait for services to be ready
- Run the complete test suite inside a container
- Save test results to `./test_results/`

### Other Docker Commands

```bash
# Quick test (services already running)
./docker_test.sh quick

# View service logs
./docker_test.sh logs

# Stop all services
./docker_test.sh stop

# Clean up everything
./docker_test.sh clean

# Open shell in test container
./docker_test.sh shell

# Check service status
./docker_test.sh status
```

## Quick Start (Outside Docker)

### Prerequisites

- Python 3.8+
- Server running (default: `http://localhost:9000`)
- Required Python packages: `requests`, `pillow`

Install dependencies:
```bash
pip install requests pillow
```

### 1. Start the Server

```bash
# Using Docker
docker-compose up -d

# Or run locally
uvicorn app.main:app --reload
```

### 2. Run the Test Suite

```bash
# Run full test suite (from host)
SERVER_URL=http://localhost:9000 python3 test_api.py

# Or use the shell script
SERVER_URL=http://localhost:9000 ./run_tests.sh
```

### 3. Test Against Different Server

```bash
# Test against a different server
SERVER_URL=http://your-server:8000 python3 test_api.py
```

## Docker vs Host Testing

### When to Use Docker Testing (Recommended)

✅ **Use Docker testing when:**
- Running in CI/CD pipelines
- Testing the complete deployment setup
- Ensuring tests run in isolated environment
- Testing internal service communication
- Want reproducible test environment

### When to Use Host Testing

✅ **Use host testing when:**
- Developing and debugging
- Need faster iteration cycles
- Want to inspect responses interactively
- Testing against remote servers

## Test Coverage

The test suite covers the following:

### 1. Health Check ✓
- Verifies server is running and accessible
- Checks API documentation endpoint

### 2. Image Submission (Base64) ✓
- Tests `/submit_job` endpoint with base64-encoded images
- Validates job creation and ID generation

### 3. Job Status Polling ✓
- Tests `/status/{job_id}` endpoint
- Polls until job completion or timeout
- Handles processing, completed, and failed states

### 4. Result Validation ✓
- Validates response structure
- Checks all required fields are present
- Verifies frame data, insights, and scores

### 5. Image URL Verification ✓
- Validates original frame URLs are accessible
- Downloads and verifies images are valid
- Checks image format and dimensions

### 6. Synchronous Detection ✓
- Tests `/detect` endpoint
- Validates immediate response format
- Checks verdict, score, and algorithm results

## Docker Testing Architecture

```
┌─────────────────────────────────────────────────┐
│  Docker Network: forgery-net                    │
│                                                  │
│  ┌──────────────┐      ┌──────────────┐        │
│  │   tester     │─────▶│   forgery-   │        │
│  │  container   │      │   detector   │        │
│  │              │      │  :8000       │        │
│  └──────────────┘      └──────┬───────┘        │
│                               │                 │
│                        ┌──────▼───────┐        │
│                        │      db      │        │
│                        │  postgres    │        │
│                        └──────────────┘        │
└─────────────────────────────────────────────────┘
        │
        ▼
   Host: localhost:9000
```

### Key Features of Docker Testing

1. **Isolated Network**: Tests run on same network as services
2. **Service Discovery**: Uses service names (e.g., `forgery-detector:8000`)
3. **Profile-based**: Test service only starts with `--profile test`
4. **Automatic Cleanup**: Services stop after tests complete
5. **Result Persistence**: Test results saved to host in `./test_results/`

## Manual Testing

### Testing with cURL (Inside Docker)

You can run manual tests inside the Docker network:

```bash
# Open shell in test container
./docker_test.sh shell

# Inside the container, run curl commands
curl http://forgery-detector:8000/docs
```

### Testing with cURL (From Host)

#### Submit a job with base64 image:
```bash
# Encode image to base64
BASE64_IMG=$(base64 -i test_image.jpg)

# Submit job (note: port 9000 from host)
curl -X POST "http://localhost:9000/submit_job" \
  -H "Content-Type: application/json" \
  -d "{\"input_data\": \"$BASE64_IMG\", \"is_url\": false}"

# Response: {"job_id": "...", "status": "queued"}
```

#### Check job status:
```bash
JOB_ID="your-job-id-here"
curl "http://localhost:9000/status/$JOB_ID"
```

#### Test detect endpoint:
```bash
curl -X POST "http://localhost:9000/detect" \
  -F "file=@test_image.jpg"
```

#### Submit job with URL:
```bash
curl -X POST "http://localhost:9000/submit_job" \
  -H "Content-Type: application/json" \
  -d '{"input_data": "https://example.com/image.jpg", "is_url": true}'
```

### Testing with Python

#### Simple test script:
```python
import requests
import base64

# Submit job
with open("test_image.jpg", "rb") as f:
    b64_data = base64.b64encode(f.read()).decode('utf-8')

response = requests.post(
    "http://localhost:8000/submit_job",
    json={"input_data": b64_data, "is_url": False}
)

job_id = response.json()["job_id"]
print(f"Job ID: {job_id}")

# Check status
import time
while True:
    status = requests.get(f"http://localhost:8000/status/{job_id}").json()
    print(f"Status: {status['status']}")

    if status["status"] == "completed":
        print("Result:", status["result"])
        break
    elif status["status"] == "failed":
        print("Error:", status.get("error"))
        break

    time.sleep(2)
```

## Test Images

The test suite includes multiple test images:

1. **test_image.jpg** (800x600) - Standard test image with shapes
2. **test_image_small.jpg** (400x300) - Small image for quick tests
3. **test_image_large.jpg** (1920x1080) - Large image for stress testing

To generate new test images:
```bash
python3 create_test_image.py
```

## Expected Results

### Successful Job Response Structure:

```json
{
  "status": "completed",
  "result": [
    {
      "frame_index": 0,
      "original_frame": "http://localhost:8000/static/job_id/frame_0/source.jpg",
      "insights": [
        {
          "algo": "Metadatos",
          "type": "metadata",
          "value": "Info",
          "data": { ... },
          "original": "http://..."
        },
        {
          "algo": "OBJECTS",
          "type": "metadata",
          "value": "5",
          "data": { ... }
        },
        {
          "algo": "SLIC",
          "type": "classic_algo",
          "value": 0.234,
          "heatmap": "http://...",
          "mask": "http://..."
        },
        ...
        {
          "algo": "Veredicto",
          "type": "classic_algo",
          "value": 0.456,
          "heatmap": "http://...",
          "mask": "http://...",
          "original": "http://..."
        }
      ],
      "max_score": 0.456
    }
  ]
}
```

## Troubleshooting

### Server not accessible
```bash
# Check if server is running
curl http://localhost:8000/docs

# Check Docker containers
docker ps

# Check logs
docker-compose logs -f
```

### Test images not found
```bash
# Generate test images
python3 create_test_image.py
```

### Jobs timing out
- Increase timeout in test script (default: 60s)
- Check server logs for errors
- Verify server has sufficient resources

### Image URL not accessible
- Check CORS settings in `app/main.py`
- Verify static file mounting is configured
- Check R2/cloud storage credentials

### Image shows as QR code or wrong content
- ✓ Fixed: Restored `prepare_image_for_save()` function in `storage.py`
- Verify images are being normalized correctly
- Check that colormaps are applied to heatmaps

## Advanced Testing

### Load Testing

Test with multiple concurrent requests:

```python
import concurrent.futures
import requests
import base64

def submit_job(image_path):
    with open(image_path, "rb") as f:
        b64_data = base64.b64encode(f.read()).decode('utf-8')

    response = requests.post(
        "http://localhost:8000/submit_job",
        json={"input_data": b64_data, "is_url": False}
    )
    return response.json()

# Submit 10 jobs concurrently
with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
    futures = [executor.submit(submit_job, "test_image.jpg") for _ in range(10)]
    results = [f.result() for f in futures]

print(f"Submitted {len(results)} jobs")
```

### Video Testing

Test with video files:

```bash
# Submit video job
BASE64_VIDEO=$(base64 -i test_video.mp4)

curl -X POST "http://localhost:8000/submit_job" \
  -H "Content-Type: application/json" \
  -d "{\"input_data\": \"$BASE64_VIDEO\", \"is_url\": false}"
```

## CI/CD Integration

Add to your CI pipeline:

```yaml
# .github/workflows/test.yml
name: API Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2

      - name: Build images
        run: |
          docker-compose build
          docker-compose --profile test build

      - name: Run tests
        run: ./docker_test.sh run

      - name: Upload test results
        if: always()
        uses: actions/upload-artifact@v2
        with:
          name: test-results
          path: test_results/

      - name: Show logs on failure
        if: failure()
        run: docker-compose logs forgery-detector

      - name: Cleanup
        if: always()
        run: docker-compose --profile test down -v
```

### GitLab CI Example

```yaml
# .gitlab-ci.yml
test:
  stage: test
  image: docker:latest
  services:
    - docker:dind
  before_script:
    - apk add --no-cache docker-compose bash
  script:
    - ./docker_test.sh run
  artifacts:
    when: always
    paths:
      - test_results/
    expire_in: 1 week
  after_script:
    - docker-compose --profile test down -v
```

## Support

If you encounter issues:

1. Check the server logs: `docker-compose logs -f`
2. Verify all dependencies are installed
3. Ensure test images exist
4. Check network connectivity
5. Review API documentation at `http://localhost:8000/docs`
