import requests
import base64
import time
import json
import sys
import os

SERVER_URL = "http://localhost:8000"

def run_test():
    print("--- 1. Generating Test Image ---")
    if not os.path.exists("test_image.jpg"):
        try:
            import create_test_image
            create_test_image.create_test_image()
            print("Created test_image.jpg")
        except ImportError:
            print("Could not import create_test_image. using dummy.")
            with open("test_image.jpg", "wb") as f:
                f.write(os.urandom(1024)) # Junk

    with open("test_image.jpg", "rb") as f:
        img_bytes = f.read()
        b64_data = base64.b64encode(img_bytes).decode('utf-8')
        print(f"Image size: {len(img_bytes)} bytes")

    print("--- 2. Submitting Job ---")
    payload = {
        "input_data": b64_data,
        "is_url": False
    }
    
    try:
        res = requests.post(f"{SERVER_URL}/submit_job", json=payload)
        res.raise_for_status()
        job_data = res.json()
        job_id = job_data["job_id"]
        print(f"Job ID: {job_id}")
    except Exception as e:
        print(f"Submission failed: {e}")
        return

    print("--- 3. Polling Status ---")
    for i in range(20):
        time.sleep(1)
        try:
            res = requests.get(f"{SERVER_URL}/status/{job_id}")
            res.raise_for_status()
            status = res.json()
            s = status["status"]
            print(f"Status: {s}")
            
            if s == "completed":
                print("Job Completed!")
                result = status.get("result", {})
                print(json.dumps(result, indent=2)[:500] + "...")
                
                # Check for QR Code URL (or any URL)
                frames = result.get("frames", [])
                if frames:
                    orig_url = frames[0].get("original_frame")
                    print(f"\nOriginal Frame URL: {orig_url}")
                    
                    if orig_url and orig_url.startswith("http"):
                        # Fetch the image to see what it is
                        print(f"Fetching result image from {orig_url}...")
                        img_res = requests.get(orig_url)
                        if img_res.status_code == 200:
                            print(f"Image fetched successfully. Size: {len(img_res.content)} bytes.")
                            with open("downloaded_result.jpg", "wb") as f:
                                f.write(img_res.content)
                            print("Saved to downloaded_result.jpg")
                        else:
                            print(f"Failed to fetch image: {img_res.status_code}")
                return
            elif s == "failed":
                print(f"Job Failed: {status.get('error')}")
                return
        except Exception as e:
            print(f"Polling failed: {e}")
            
    print("Timeout waiting for job.")

if __name__ == "__main__":
    run_test()
