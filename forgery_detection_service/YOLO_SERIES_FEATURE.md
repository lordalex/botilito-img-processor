# YOLO Series Feature

## Overview

The YOLO Series feature runs all forgery detection algorithms on each object detected by YOLO, providing detailed analysis of individual objects within the image.

## How It Works

### Pipeline Flow

1. **Object Detection**: YOLO detects objects in the main image
2. **Crop Extraction**: Each detected object is extracted with its bounding box
3. **Individual Analysis**: All forgery detection algorithms run on each crop:
   - SLIC (Superpixel segmentation)
   - ELA (Error Level Analysis)
   - Noise detection
   - DCT ghosting analysis
   - Frequency analysis
   - Border artifact detection
   - Copy-move detection
   - Clone noise detection
   - Segmented consistency analysis
4. **Result Compilation**: Each crop gets its own verdict, heatmap, mask, and algorithm scores

### Architecture

```
Original Image
      ↓
[YOLO Detection] → Detects N objects
      ↓
For each object:
      ↓
[Extract Crop] → Crop with bbox [x1,y1,x2,y2]
      ↓
[Run All Algorithms]
      ├─ SLIC
      ├─ ELA
      ├─ Noise
      ├─ DCT Ghosting
      ├─ Frequency
      ├─ Borders
      ├─ Clone Detection
      ├─ Clone Noise
      └─ Segment Analysis
      ↓
[Generate Results]
      ├─ Verdict Score
      ├─ Heatmap
      ├─ Mask
      └─ Compound Image
      ↓
[Add to Insights]
```

## Response Structure

### Before YOLO Series

```json
{
  "algo": "OBJECTS",
  "type": "metadata",
  "value": "3",
  "data": {
    "crops": [
      {
        "class": "person",
        "url": "http://...",
        "confidence": 0.95
      }
    ],
    "context_url": "http://..."
  }
}
```

### After YOLO Series

```json
{
  "algo": "OBJECTS",
  "type": "metadata",
  "value": "3",
  "data": {
    "crops": [
      {
        "class": "person",
        "url": "http://.../obj_0_person.jpg",
        "confidence": 0.95,
        "bbox": [100, 200, 300, 500],
        "analysis": {
          "verdict_score": 0.234,
          "verdict": "Clean",
          "heatmap": "http://.../obj_0_person_heatmap.jpg",
          "mask": "http://.../obj_0_person_mask.jpg",
          "compound": "http://.../obj_0_person_compound.jpg",
          "algorithms": [
            {"name": "SLIC", "score": 0.12},
            {"name": "ELA", "score": 0.34},
            {"name": "NOISE", "score": 0.23},
            {"name": "GHOSTING", "score": 0.15},
            {"name": "FREQUENCY", "score": 0.0},
            {"name": "BORDERS", "score": 0.18},
            {"name": "CLONE", "score": 0.0},
            {"name": "CLONE_NOISE", "score": 0.0},
            {"name": "SEGMENT_ANALYSIS", "score": 0.28}
          ],
          "scene": {
            "mode": "balanced",
            "contrast": 45.2,
            "texture": 0.342
          }
        }
      },
      {
        "class": "car",
        "url": "http://.../obj_1_car.jpg",
        "confidence": 0.87,
        "bbox": [400, 300, 600, 500],
        "analysis": {
          "verdict_score": 0.678,
          "verdict": "Suspicious",
          "heatmap": "http://.../obj_1_car_heatmap.jpg",
          "mask": "http://.../obj_1_car_mask.jpg",
          "compound": "http://.../obj_1_car_compound.jpg",
          "algorithms": [
            {"name": "SLIC", "score": 0.45},
            {"name": "ELA", "score": 0.89},
            {"name": "NOISE", "score": 0.56},
            ...
          ],
          "scene": {
            "mode": "balanced",
            "contrast": 52.1,
            "texture": 0.412
          }
        }
      }
    ],
    "context_url": "http://.../context_512px.jpg",
    "analyzed": 2
  }
}
```

## Key Fields

### Crop Data

- **class**: Object class name (e.g., "person", "car", "dog")
- **url**: URL to the cropped object image
- **confidence**: YOLO detection confidence (0-1)
- **bbox**: Bounding box coordinates [x1, y1, x2, y2]

### Analysis Data

- **verdict_score**: Overall forgery score for this object (0-1)
- **verdict**: "Clean" (< 0.5) or "Suspicious" (>= 0.5)
- **heatmap**: URL to forgery heatmap for this object
- **mask**: URL to binary mask for this object
- **compound**: URL to compound visualization (original + heatmap overlay)
- **algorithms**: Array of algorithm results with name and score
- **scene**: Scene complexity analysis results

## Use Cases

### 1. Object-Specific Tampering Detection

Detect if specific objects (e.g., faces, logos) have been manipulated:

```python
result = get_job_status(job_id)
objects = result["result"][0]["insights"][1]["data"]["crops"]

for obj in objects:
    if obj["class"] == "person":
        analysis = obj.get("analysis", {})
        if analysis.get("verdict") == "Suspicious":
            print(f"Suspicious person detected!")
            print(f"Score: {analysis['verdict_score']}")
            print(f"Heatmap: {analysis['heatmap']}")
```

### 2. Comparative Analysis

Compare forgery levels between different objects:

```python
for obj in objects:
    cls = obj["class"]
    score = obj.get("analysis", {}).get("verdict_score", 0)
    print(f"{cls}: {score:.3f}")
```

### 3. Algorithm Performance Per Object

See which algorithms detect issues in specific objects:

```python
for obj in objects:
    analysis = obj.get("analysis", {})
    algos = analysis.get("algorithms", [])

    print(f"\nObject: {obj['class']}")
    for algo in algos:
        if algo["score"] > 0.5:
            print(f"  {algo['name']}: {algo['score']:.3f} ⚠️")
```

## Performance Considerations

### Processing Time

- **Without YOLO Series**: ~2-5 seconds per image
- **With YOLO Series**: ~2-5 seconds + (N objects × ~2-3 seconds)
- Example: Image with 3 objects = ~8-14 seconds total

### Resource Usage

- Each crop analysis runs all 9 algorithms
- Memory usage increases with number of detected objects
- Recommended: Limit to 5 objects (already implemented)

### Optimization

The feature is optimized by:
1. **Async Processing**: Uses async/await for efficient execution
2. **Object Limit**: Maximum 5 objects analyzed (in `detect_and_crop`)
3. **Error Handling**: Individual crop failures don't stop the pipeline
4. **Graceful Degradation**: If analysis fails, returns crop without analysis

## Logging

The feature provides detailed logging:

```
🎯 Running object detection (YOLO)...
🔍 Starting Object Detection for job abc-123...
Running YOLO inference...
✅ YOLO inference complete. Found 1 result sets
✅ Object Detection Complete. Found 3 crops
✅ Object detection complete. Found 3 objects
🔬 Running YOLO series: analyzing detected objects...
🔬 Analyzing 3 object crops with forgery algorithms...
✅ Crop 1 analyzed: verdict_score=0.234
✅ Crop 2 analyzed: verdict_score=0.678
✅ Crop 3 analyzed: verdict_score=0.123
✅ Completed analysis of 3 crops
✅ YOLO series complete. Analyzed 3 objects
```

## Configuration

### Disabling YOLO Series

To disable the feature (for faster processing), modify `app/main.py`:

```python
# Comment out or remove these lines:
if crops:
    logger.info("🔬 Running YOLO series: analyzing detected objects...")
    analyzed_crops = await analyze_object_crops(crops, src_bgr, job_id, 0, detector)
    logger.info(f"✅ YOLO series complete. Analyzed {len(analyzed_crops)} objects")
else:
    analyzed_crops = []

# And change:
"crops": analyzed_crops if crops else [],
# To:
"crops": crops,
```

### Adjusting Object Limit

In `app/objects.py`, line 76:

```python
return crops[:5]  # Change 5 to desired limit
```

## Error Handling

The feature includes comprehensive error handling:

1. **Missing BBox**: Skips analysis, returns original crop data
2. **Empty Crop**: Logs warning, returns original crop data
3. **Encoding Failure**: Logs error, returns original crop data
4. **Analysis Error**: Logs full traceback, returns original crop data

This ensures the pipeline never fails due to crop analysis issues.

## Testing

### Test with YOLO Series

```bash
# Run test pipeline
python3 test_pipeline.py

# Check for YOLO series logs
docker-compose logs -f forgery-detector | grep "YOLO series"
```

### Verify Results

```python
import requests

response = requests.get(f"http://localhost:9000/status/{job_id}")
result = response.json()

# Check if objects have analysis
objects = result["result"][0]["insights"][1]["data"]["crops"]
for obj in objects:
    assert "analysis" in obj
    assert "verdict_score" in obj["analysis"]
    assert "algorithms" in obj["analysis"]
    print(f"✓ {obj['class']} analyzed successfully")
```

## Files Modified

1. **app/objects.py**
   - Added `analyze_object_crops()` async function
   - Added `bbox` to crop data structure
   - Added `numpy` import

2. **app/main.py**
   - Added `analyze_object_crops` import
   - Added YOLO series calls in image processing
   - Added YOLO series calls in video processing
   - Updated insights structure with analyzed crops

## Future Enhancements

1. **Parallel Processing**: Process multiple crops in parallel
2. **Selective Algorithms**: Allow choosing which algorithms to run on crops
3. **Confidence Threshold**: Only analyze objects above certain confidence
4. **Class-Specific Analysis**: Different algorithms for different object types
5. **Batch Processing**: Analyze multiple crops together for efficiency

---

**Status**: ✅ Feature implemented and ready for testing
