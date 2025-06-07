import os
import json
import base64
import boto3
import cv2
import numpy as np
from ultralytics import YOLO

# Avoid Ultralyics warning about not being able to write to ~/.config
os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/Ultralytics")

# S3 client for downloading models
s3 = boto3.client("s3")

# Global Cache: Model Instances and Category Dictionaries
yolo_model  = None
class_names = None

# Bucket & Key of the model on S3 (configured in the Lambda console environment variables)
MODEL_S3_BUCKET = os.environ["MODEL_S3_BUCKET"]  # e.g. birdtag-uploads-group1
MODEL_S3_KEY    = os.environ["MODEL_S3_KEY"]     # e.g. models/model.pt

def load_yolo_model(tmp_path="/tmp/model.pt"):
    """
    Singleton loading of the YOLO model:
    - Download from S3 to /tmp/model.pt during the first run
    - Subsequent calls directly reuse the cache
    """
    global yolo_model, class_names

    if yolo_model is None:
        if not os.path.exists(tmp_path):
            print(f"Downloading model s3://{MODEL_S3_BUCKET}/{MODEL_S3_KEY} → {tmp_path}")
            s3.download_file(MODEL_S3_BUCKET, MODEL_S3_KEY, tmp_path)
        else:
            print(f"Model already cached at {tmp_path}")

        yolo_model  = YOLO(tmp_path)
        class_names = yolo_model.names
        print("YOLO model loaded, classes:", class_names)

    return yolo_model, class_names

def lambda_handler(event, context):
    """
    API GW Proxy Integration:
    - Frontend sends { "image": "<base64 string>" }
    - Returns { "tags": { "Crow": 2, ... } }
    """
    try:
        # 1) Parsing the request body
        body = event.get("body", "")
        if event.get("isBase64Encoded", False):
            body = base64.b64decode(body).decode("utf-8")
        payload = json.loads(body)

        # 2) Get the base64 image
        img_b64 = payload.get("image")
        if not img_b64:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing 'image' field"})
            }

        # 3) Decoding to OpenCV image
        img_data = base64.b64decode(img_b64)
        arr = np.frombuffer(img_data, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Invalid image data"})
            }

        # 4) reasoning
        model, names = load_yolo_model()
        result = model(img)[0]
        cls_ids = result.boxes.cls.cpu().numpy()
        confs   = result.boxes.conf.cpu().numpy()

        # 5) statistics
        counts = {}
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5: 
                continue
            bird = names.get(int(cid), str(cid))
            counts[bird] = counts.get(bird, 0) + 1

        # 6) Return to the front end
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"tags": counts})
        }

    except Exception as e:
        print("Error in lambda_handler:", e)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }
