#!/usr/bin/env python3
"""
Comprehensive API Testing Script for Forgery Detection Service

This script tests all endpoints and validates the image processing pipeline.
"""

import requests
import base64
import time
import json
import sys
import os
from pathlib import Path
from typing import Dict, Any, Optional

# Configuration
SERVER_URL = os.getenv("SERVER_URL", "http://localhost:8000")
TIMEOUT = int(os.getenv("TIMEOUT", "60"))  # seconds to wait for job completion
TEST_RESULTS_DIR = os.getenv("TEST_RESULTS_DIR", ".")

class Colors:
    """ANSI color codes for terminal output"""
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    BOLD = '\033[1m'
    END = '\033[0m'

def print_header(text: str):
    """Print a formatted header"""
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text.center(60)}{Colors.END}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*60}{Colors.END}\n")

def print_success(text: str):
    """Print success message"""
    print(f"{Colors.GREEN}✓ {text}{Colors.END}")

def print_error(text: str):
    """Print error message"""
    print(f"{Colors.RED}✗ {text}{Colors.END}")

def print_info(text: str):
    """Print info message"""
    print(f"{Colors.YELLOW}ℹ {text}{Colors.END}")

def ensure_test_images():
    """Ensure test images exist"""
    print_header("Preparing Test Images")

    if not os.path.exists("test_image.jpg"):
        print_info("Test images not found. Creating them...")
        try:
            import create_test_image
            create_test_image.create_test_image()
            create_test_image.create_test_image("test_image_small.jpg", (400, 300))
            print_success("Test images created successfully")
        except Exception as e:
            print_error(f"Failed to create test images: {e}")
            return False
    else:
        print_success("Test images found")

    return True

def test_health_check():
    """Test if server is running"""
    print_header("Health Check")
    try:
        response = requests.get(f"{SERVER_URL}/docs", timeout=5)
        if response.status_code == 200:
            print_success("Server is running and responding")
            return True
        else:
            print_error(f"Server returned status code: {response.status_code}")
            return False
    except requests.exceptions.RequestException as e:
        print_error(f"Cannot connect to server: {e}")
        print_info(f"Make sure the server is running at {SERVER_URL}")
        return False

def test_submit_job_base64(image_path: str) -> Optional[str]:
    """Test /submit_job endpoint with base64 encoded image"""
    print_header(f"Testing /submit_job (Base64) with {image_path}")

    try:
        # Read and encode image
        with open(image_path, "rb") as f:
            img_bytes = f.read()
            b64_data = base64.b64encode(img_bytes).decode('utf-8')

        print_info(f"Image size: {len(img_bytes)} bytes")
        print_info(f"Base64 size: {len(b64_data)} characters")

        # Submit job
        payload = {
            "input_data": b64_data,
            "is_url": False
        }

        response = requests.post(f"{SERVER_URL}/submit_job", json=payload)
        response.raise_for_status()

        job_data = response.json()
        job_id = job_data.get("job_id")

        if job_id:
            print_success(f"Job submitted successfully: {job_id}")
            return job_id
        else:
            print_error("No job_id in response")
            return None

    except Exception as e:
        print_error(f"Failed to submit job: {e}")
        return None

def test_submit_job_url(image_url: str) -> Optional[str]:
    """Test /submit_job endpoint with URL"""
    print_header(f"Testing /submit_job (URL)")

    try:
        payload = {
            "input_data": image_url,
            "is_url": True
        }

        response = requests.post(f"{SERVER_URL}/submit_job", json=payload)
        response.raise_for_status()

        job_data = response.json()
        job_id = job_data.get("job_id")

        if job_id:
            print_success(f"Job submitted successfully: {job_id}")
            return job_id
        else:
            print_error("No job_id in response")
            return None

    except Exception as e:
        print_error(f"Failed to submit job: {e}")
        return None

def poll_job_status(job_id: str, timeout: int = TIMEOUT) -> Optional[Dict[str, Any]]:
    """Poll job status until completion or timeout"""
    print_header(f"Polling Job Status: {job_id}")

    start_time = time.time()
    poll_count = 0

    while time.time() - start_time < timeout:
        poll_count += 1
        try:
            response = requests.get(f"{SERVER_URL}/status/{job_id}")
            response.raise_for_status()
            status_data = response.json()

            status = status_data.get("status")
            print_info(f"Poll #{poll_count}: Status = {status}")

            if status == "completed":
                print_success("Job completed successfully!")
                return status_data
            elif status == "failed":
                error = status_data.get("error", "Unknown error")
                print_error(f"Job failed: {error}")
                return status_data
            elif status == "processing":
                time.sleep(2)
            else:
                time.sleep(1)

        except Exception as e:
            print_error(f"Error polling status: {e}")
            time.sleep(2)

    print_error(f"Timeout after {timeout} seconds")
    return None

def validate_result(status_data: Dict[str, Any]) -> bool:
    """Validate the structure and content of the result"""
    print_header("Validating Result Structure")

    result = status_data.get("result")
    if not result:
        print_error("No result data in response")
        return False

    # Check if it's video or image result
    if isinstance(result, dict) and "frames" in result:
        # Video result
        frames = result.get("frames", [])
        print_info(f"Video result with {len(frames)} frames")
    elif isinstance(result, list):
        # Image result
        frames = result
        print_info(f"Image result with {len(frames)} frames")
    else:
        print_error("Unknown result format")
        return False

    if not frames:
        print_error("No frames in result")
        return False

    frame = frames[0]

    # Validate frame structure
    required_fields = ["frame_index", "original_frame", "insights", "max_score"]
    for field in required_fields:
        if field not in frame:
            print_error(f"Missing required field: {field}")
            return False
        else:
            print_success(f"Field present: {field}")

    # Validate original_frame URL
    original_url = frame.get("original_frame")
    if original_url:
        print_info(f"Original frame URL: {original_url}")
        try:
            img_response = requests.head(original_url, timeout=5)
            if img_response.status_code == 200:
                print_success("Original frame URL is accessible")
            else:
                print_error(f"Original frame URL returned {img_response.status_code}")
        except:
            print_error("Could not verify original frame URL")

    # Validate insights
    insights = frame.get("insights", [])
    print_info(f"Number of insights: {len(insights)}")

    for i, insight in enumerate(insights):
        algo_name = insight.get("algo", f"Insight {i}")
        insight_type = insight.get("type", "unknown")
        print_success(f"  - {algo_name} ({insight_type})")

    # Validate verdict score
    max_score = frame.get("max_score")
    print_info(f"Verdict score: {max_score:.4f}")

    return True

def download_and_verify_image(url: str, save_path: str) -> bool:
    """Download an image and verify it's valid"""
    try:
        # If running in Docker, replace localhost with service name
        if "localhost" in url and os.getenv("SERVER_URL", "").startswith("http://forgery-detector"):
            url = url.replace("localhost:8000", "forgery-detector:8000")

        response = requests.get(url, timeout=10)
        response.raise_for_status()

        output_path = os.path.join(TEST_RESULTS_DIR, save_path)
        with open(output_path, "wb") as f:
            f.write(response.content)

        # Try to verify it's a valid image
        from PIL import Image
        img = Image.open(output_path)
        img.verify()

        print_success(f"Downloaded and verified: {save_path} ({img.size[0]}x{img.size[1]})")
        return True
    except Exception as e:
        print_error(f"Failed to download/verify image: {e}")
        return False

def test_detect_endpoint(image_path: str):
    """Test the /detect endpoint (synchronous)"""
    print_header(f"Testing /detect Endpoint with {image_path}")

    try:
        with open(image_path, "rb") as f:
            files = {"file": (os.path.basename(image_path), f, "image/jpeg")}
            response = requests.post(f"{SERVER_URL}/detect", files=files, timeout=30)
            response.raise_for_status()

        result = response.json()
        print_success("Detect endpoint responded successfully")

        if isinstance(result, list) and len(result) > 0:
            frame = result[0]
            summary = frame.get("summary", {})
            verdict = summary.get("verdict", "Unknown")
            score = summary.get("score", 0)

            print_info(f"Verdict: {verdict}")
            print_info(f"Score: {score:.4f}")
            print_info(f"Algorithms: {len(frame.get('algorithms', []))}")

            return True
        else:
            print_error("Unexpected response format")
            return False

    except Exception as e:
        print_error(f"Failed to test /detect endpoint: {e}")
        return False

def run_full_test_suite():
    """Run the complete test suite"""
    print(f"\n{Colors.BOLD}Forgery Detection API Test Suite{Colors.END}")
    print(f"{Colors.BOLD}Server: {SERVER_URL}{Colors.END}\n")

    results = {
        "total": 0,
        "passed": 0,
        "failed": 0
    }

    # Test 1: Health check
    results["total"] += 1
    if not test_health_check():
        results["failed"] += 1
        print_error("Server is not accessible. Cannot continue tests.")
        return results
    results["passed"] += 1

    # Test 2: Ensure test images
    if not ensure_test_images():
        print_error("Cannot create test images. Stopping tests.")
        return results

    # Test 3: Submit job with base64
    results["total"] += 1
    job_id = test_submit_job_base64("test_image.jpg")
    if job_id:
        results["passed"] += 1

        # Test 4: Poll status
        results["total"] += 1
        status_data = poll_job_status(job_id)
        if status_data and status_data.get("status") == "completed":
            results["passed"] += 1

            # Test 5: Validate result
            results["total"] += 1
            if validate_result(status_data):
                results["passed"] += 1

                # Test 6: Download and verify original image
                results["total"] += 1
                result = status_data.get("result")
                frames = result if isinstance(result, list) else result.get("frames", [])
                if frames:
                    original_url = frames[0].get("original_frame")
                    if download_and_verify_image(original_url, "downloaded_original.jpg"):
                        results["passed"] += 1
                    else:
                        results["failed"] += 1
                else:
                    results["failed"] += 1
            else:
                results["failed"] += 1
        else:
            results["failed"] += 1
    else:
        results["failed"] += 1

    # Test 7: Test /detect endpoint
    results["total"] += 1
    if test_detect_endpoint("test_image.jpg"):
        results["passed"] += 1
    else:
        results["failed"] += 1

    return results

def print_summary(results: Dict[str, int]):
    """Print test summary"""
    print_header("Test Summary")

    total = results["total"]
    passed = results["passed"]
    failed = results["failed"]

    print(f"Total Tests:  {total}")
    print(f"{Colors.GREEN}Passed:       {passed}{Colors.END}")
    print(f"{Colors.RED}Failed:       {failed}{Colors.END}")

    if failed == 0:
        print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 All tests passed!{Colors.END}\n")
        return 0
    else:
        print(f"\n{Colors.RED}{Colors.BOLD}⚠️  Some tests failed{Colors.END}\n")
        return 1

if __name__ == "__main__":
    try:
        results = run_full_test_suite()
        exit_code = print_summary(results)
        sys.exit(exit_code)
    except KeyboardInterrupt:
        print(f"\n{Colors.YELLOW}Tests interrupted by user{Colors.END}")
        sys.exit(1)
    except Exception as e:
        print_error(f"Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
