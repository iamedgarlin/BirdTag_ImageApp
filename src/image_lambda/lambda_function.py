import os
import json
import base64
import boto3
import cv2
import numpy as np
from ultralytics import YOLO

# Redirect Ultralytics config directory to a writable location
os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/Ultralytics")

# S3 client for downloading the model
s3 = boto3.client("s3")

# Global cache for the YOLO model and class names
yolo_model = None
class_names = None

# Read model bucket and key from environment variables
MODEL_S3_BUCKET = os.environ["MODEL_S3_BUCKET"]
MODEL_S3_KEY    = os.environ["MODEL_S3_KEY"]

def load_yolo_model(tmp_path="/tmp/model.pt"):
    """
    Download the model from S3 to /tmp once, then load and cache it.
    Subsequent calls will reuse the cached model.
    """
    global yolo_model, class_names

    if yolo_model is None:
        if not os.path.exists(tmp_path):
            print(f"Downloading model from s3://{MODEL_S3_BUCKET}/{MODEL_S3_KEY} to {tmp_path}")
            s3.download_file(MODEL_S3_BUCKET, MODEL_S3_KEY, tmp_path)
        else:
            print(f"Model already exists at {tmp_path}")

        yolo_model = YOLO(tmp_path)
        class_names = yolo_model.names
        print("Loaded YOLO model, classes:", class_names)

    return yolo_model, class_names

def lambda_handler(event, context):
    """
    Handle both:
      1) GET requests with ?base64=<base64_image>
      2) POST requests with JSON body { "image": "<base64_image>" }

    Returns JSON: { "tags": { "<class>": count, ... } }
    """
    try:
        # Try to get base64 from query string for GET
        img_b64 = None
        params = event.get("queryStringParameters")
        if params and params.get("base64"):
            img_b64 = params["base64"]
        else:
            # Otherwise parse POST body
            body = event.get("body", "")
            if event.get("isBase64Encoded", False):
                body = base64.b64decode(body).decode("utf-8")
            data = json.loads(body or "{}")
            img_b64 = data.get("image")

        if not img_b64:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing image data"})
            }

        # Decode base64 to OpenCV image
        img_data = base64.b64decode(img_b64)
        arr = np.frombuffer(img_data, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Invalid image data"})
            }

        # Run inference
        model, names = load_yolo_model()
        result = model(img)[0]
        cls_ids = result.boxes.cls.cpu().numpy()
        confs   = result.boxes.conf.cpu().numpy()

        # Count detections per class
        counts = {}
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5:
                continue
            label = names.get(int(cid), str(cid))
            counts[label] = counts.get(label, 0) + 1

        # Return JSON response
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
