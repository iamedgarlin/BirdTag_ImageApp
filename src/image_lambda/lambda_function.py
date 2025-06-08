import os
import json
import boto3
import cv2
import numpy as np
from ultralytics import YOLO

os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/Ultralytics")

s3 = boto3.client("s3")
MODEL_S3_BUCKET = os.environ["MODEL_S3_BUCKET"]
MODEL_S3_KEY = os.environ["MODEL_S3_KEY"]

# Global cache for the YOLO model
yolo_model = None
class_names = None

def load_yolo_model(tmp_path="/tmp/model.pt"):
    """Download model from S3 and load it."""
    global yolo_model, class_names
    if yolo_model is None:
        if not os.path.exists(tmp_path):
            print(f"Downloading model from s3://{MODEL_S3_BUCKET}/{MODEL_S3_KEY}")
            s3.download_file(MODEL_S3_BUCKET, MODEL_S3_KEY, tmp_path)
        yolo_model = YOLO(tmp_path)
        class_names = yolo_model.names
        print("YOLO model loaded, classes:", class_names)
    return yolo_model, class_names

def lambda_handler(event, context):
    """
    This function is triggered by an S3 upload event in the temp/ directory.
    It processes the uploaded image to find and return tags.
    """
    try:
        # 1. Get bucket and key from the S3 event
        s3_event = event['Records'][0]['s3']
        bucket = s3_event['bucket']['name']
        key = s3_event['object']['key']
        
        # Ensure the trigger is for the temp/ directory to avoid loops
        if not key.startswith("temp/"):
            print(f"Object {key} is not in temp/ directory. Skipping.")
            return

        print(f"Processing s3://{bucket}/{key}")
        
        # 2. Download the image to the /tmp directory
        download_path = f"/tmp/{os.path.basename(key)}"
        s3.download_file(bucket, key, download_path)

        # 3. Decode the image with OpenCV
        img = cv2.imread(download_path)
        if img is None:
            raise ValueError("Could not read the downloaded image.")

        # 4. Run inference
        model, names = load_yolo_model()
        result = model(img)[0]
        cls_ids = result.boxes.cls.cpu().numpy()
        confs = result.boxes.conf.cpu().numpy()

        # 5. Count detections per class
        counts = {}
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5:
                continue
            label = names.get(int(cid), str(cid))
            counts[label] = counts.get(label, 0) + 1
        
        print(f"Detected tags: {counts}")
        
        # ADJUSTMENT 2: The function's job is done. It returns the tags.
        # The database query is handled by a different Lambda.
        return {
            "statusCode": 200,
            "body": json.dumps({"tags": counts})
        }

    except Exception as e:
        print(f"Error processing image: {e}")
        # To get the response body with the error, you might want to return it
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }

    finally:
        # 6. IMPORTANT: Delete the uploaded query file to not store it
        if 'bucket' in locals() and 'key' in locals():
            try:
                print(f"Deleting temporary file s3://{bucket}/{key}")
                s3.delete_object(Bucket=bucket, Key=key)
            except Exception as e:
                print(f"Error deleting object s3://{bucket}/{key}: {e}")