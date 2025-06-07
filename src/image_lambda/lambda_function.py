import os
import json
import base64
import cv2
import numpy as np
from ultralytics import YOLO

# Model Cache
yolo_model  = None
class_names = None

# Read the S3 location of the model from the environment variable. If you package the model into an image, you can also change it directly to the local path
MODEL_S3_PATH = os.environ.get("MODEL_PATH", "/opt/model.pt")

def load_yolo_model():
    """
    Load the YOLO model in a single instance.
    If you have copied model.pt to the image, you can also load it directly from MODEL_S3_PATH.
    """
    global yolo_model, class_names
    if yolo_model is None:
        # If MODEL_S3_PATH starts with s3://, you can download to /tmp; this example assumes the model is already included in the image
        yolo_model = YOLO(MODEL_S3_PATH)
        class_names = yolo_model.names
    return yolo_model, class_names

def lambda_handler(event, context):
    """
    API Gateway Proxy Integration entry:
    The frontend passes JSON, and the body field contains "image": base64-encoded image bytes.
    Return JSON: {"tags": {"Crow": 2, "Pigeon":5, ...}}
    """
    try:
        # 1. Parsing the request body
        body = event.get("body", "")
        if event.get("isBase64Encoded", False):
            body = base64.b64decode(body).decode("utf-8")
        payload = json.loads(body)

        img_b64 = payload.get("image")
        if not img_b64:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing 'image' field"})
            }

        # 2. Decode base64
        img_data = base64.b64decode(img_b64)
        arr = np.frombuffer(img_data, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Invalid image data")

        # 3. Reasoning
        model, names = load_yolo_model()
        result = model(img)[0]
        cls_ids = result.boxes.cls.cpu().numpy()
        confs   = result.boxes.conf.cpu().numpy()

        # 4. Statistics
        counts = {}
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5:
                continue
            bird = names.get(int(cid), str(cid))
            counts[bird] = counts.get(bird, 0) + 1

        # 5. Return
        return {
            "statusCode": 200,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"tags": counts})
        }

    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }
