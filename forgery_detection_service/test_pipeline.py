#!/usr/bin/env python3
"""
Simple pipeline test to verify job processing works end-to-end
"""

import requests
import base64
import time
import sys
import os

SERVER_URL = os.getenv("SERVER_URL", "http://localhost:9000")

def test_pipeline():
    print("=" * 60)
    print("PIPELINE TEST")
    print("=" * 60)

    # 1. Create test image
    print("\n[1/5] Creating test image...")
    try:
        import create_test_image
        create_test_image.create_test_image()
        print("✓ Test image created")
    except Exception as e:
        print(f"✗ Failed to create test image: {e}")
        return False

    # 2. Encode image
    print("\n[2/5] Encoding image to base64...")
    try:
        with open("test_image.jpg", "rb") as f:
            img_bytes = f.read()
            b64_data = base64.b64encode(img_bytes).decode('utf-8')
        print(f"✓ Image encoded ({len(img_bytes)} bytes)")
    except Exception as e:
        print(f"✗ Failed to encode image: {e}")
        return False

    # 3. Submit job
    print("\n[3/5] Submitting job...")
    try:
        response = requests.post(
            f"{SERVER_URL}/submit_job",
            json={"input_data": b64_data, "is_url": False},
            timeout=10
        )
        response.raise_for_status()
        job_data = response.json()
        job_id = job_data.get("job_id")
        print(f"✓ Job submitted: {job_id}")
    except Exception as e:
        print(f"✗ Failed to submit job: {e}")
        return False

    # 4. Poll status
    print("\n[4/5] Polling job status...")
    max_attempts = 60
    for attempt in range(1, max_attempts + 1):
        try:
            response = requests.get(f"{SERVER_URL}/status/{job_id}", timeout=5)
            response.raise_for_status()
            status_data = response.json()
            status = status_data.get("status")

            print(f"  Attempt {attempt}/{max_attempts}: {status}")

            if status == "completed":
                print("✓ Job completed!")
                result = status_data.get("result")

                # Check result structure
                if isinstance(result, list) and len(result) > 0:
                    frame = result[0]
                    insights = frame.get("insights", [])
                    print(f"  - Insights: {len(insights)}")
                    print(f"  - Max score: {frame.get('max_score')}")
                    print(f"  - Original frame: {frame.get('original_frame')}")

                    # List all insights
                    for insight in insights:
                        algo = insight.get("algo", "Unknown")
                        itype = insight.get("type", "unknown")
                        value = insight.get("value", "N/A")
                        print(f"    • {algo} ({itype}): {value}")

                return True
            elif status == "failed":
                error = status_data.get("error", "Unknown error")
                print(f"✗ Job failed: {error}")
                return False
            elif status == "processing":
                progress = status_data.get("progress")
                if progress:
                    print(f"    Progress: {progress}")

            time.sleep(2)
        except Exception as e:
            print(f"  Error polling: {e}")
            time.sleep(2)

    print(f"✗ Timeout after {max_attempts * 2} seconds")
    return False

if __name__ == "__main__":
    print(f"Testing server at: {SERVER_URL}\n")

    # Check server health
    try:
        response = requests.get(f"{SERVER_URL}/docs", timeout=5)
        if response.status_code == 200:
            print("✓ Server is accessible")
        else:
            print(f"✗ Server returned {response.status_code}")
            sys.exit(1)
    except Exception as e:
        print(f"✗ Cannot connect to server: {e}")
        print(f"   Make sure server is running at {SERVER_URL}")
        sys.exit(1)

    # Run test
    success = test_pipeline()

    print("\n" + "=" * 60)
    if success:
        print("✓ PIPELINE TEST PASSED")
        print("=" * 60)
        sys.exit(0)
    else:
        print("✗ PIPELINE TEST FAILED")
        print("=" * 60)
        sys.exit(1)
