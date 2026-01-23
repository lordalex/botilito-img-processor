# YOLO Series Feature - Quick Summary

## What It Does

Runs **all forgery detection algorithms** on **each object** detected by YOLO, providing per-object tampering analysis.

## Example Output

For an image with 3 detected objects (person, car, dog):

```json
{
  "algo": "OBJECTS",
  "data": {
    "crops": [
      {
        "class": "person",
        "confidence": 0.95,
        "analysis": {
          "verdict_score": 0.234,
          "verdict": "Clean",
          "heatmap": "http://.../obj_0_person_heatmap.jpg",
          "algorithms": [
            {"name": "SLIC", "score": 0.12},
            {"name": "ELA", "score": 0.34},
            {"name": "NOISE", "score": 0.23},
            ... 6 more algorithms
          ]
        }
      },
      {
        "class": "car",
        "confidence": 0.87,
        "analysis": {
          "verdict_score": 0.678,
          "verdict": "Suspicious",
          "heatmap": "http://.../obj_1_car_heatmap.jpg",
          "algorithms": [...]
        }
      }
    ],
    "analyzed": 2
  }
}
```

## Key Benefits

1. **Per-Object Analysis**: See which specific objects are tampered
2. **Detailed Insights**: Each object gets full algorithm suite
3. **Visual Results**: Heatmaps and masks for each object
4. **Algorithm Breakdown**: See which algorithms detect issues per object

## Processing Time

- Base image: ~3 seconds
- Each object: +2-3 seconds
- Example: Image with 3 objects = ~9-12 seconds total

## What Gets Analyzed

Each object is analyzed with:
- ✅ SLIC (Superpixel segmentation)
- ✅ ELA (Error Level Analysis)
- ✅ Noise detection
- ✅ DCT ghosting
- ✅ Frequency analysis
- ✅ Border artifacts
- ✅ Copy-move detection
- ✅ Clone noise detection
- ✅ Segment consistency

## Files Modified

- `app/objects.py` - Added `analyze_object_crops()` function
- `app/main.py` - Integrated YOLO series into pipeline

## Testing

```bash
# Test the feature
python3 test_pipeline.py

# Check logs
docker-compose logs -f forgery-detector | grep "YOLO series"
```

## Use Case Example

```python
# Find suspicious objects
result = get_job_status(job_id)
objects = result["result"][0]["insights"][1]["data"]["crops"]

for obj in objects:
    if obj.get("analysis", {}).get("verdict") == "Suspicious":
        print(f"⚠️ Suspicious {obj['class']} detected!")
        print(f"Score: {obj['analysis']['verdict_score']}")
        print(f"Heatmap: {obj['analysis']['heatmap']}")
```

---

See **YOLO_SERIES_FEATURE.md** for complete documentation.
