import os
import json
import boto3
import tempfile
import cv2
from ultralytics import YOLO
from urllib.parse import unquote_plus

# S3 / DynamoDB Client
s3_client = boto3.client('s3')
dynamodb   = boto3.client('dynamodb')

# Read the DynamoDB table name from the environment variable
# If not set in the Lambda console, the default "BirdMediaFiles" is used
DDB_TABLE = os.environ.get("DDB_TABLE", "BirdMediaFiles")

# The location where the model is stored on S3
MODEL_S3_BUCKET = "monash-birdtag-uploads-group1"
MODEL_S3_KEY = "models/model.pt"  # The model is also uploaded to S3: monash-birdtag-uploads-group1/models/model.pt

# Model and category dictionary, only loaded at the first cold start
yolo_model  = None
class_names = None

def load_yolo_model(tmp_path="/tmp/model.pt"):
    """
    If /tmp/model.pt does not exist, download it from S3;
    Then load it into memory once using YOLO(local) and reuse it later.
    """
    global yolo_model, class_names

    if yolo_model is None:
        os.makedirs(os.path.dirname(tmp_path), exist_ok=True)

        if not os.path.exists(tmp_path):
            print("Model not found in /tmp; downloading from S3...")
            s3_client.download_file(MODEL_S3_BUCKET, MODEL_S3_KEY, tmp_path)
            print("Model downloaded to", tmp_path)
        else:
            print("Model already cached at", tmp_path)

        # Loading with Ultralytics YOLO
        yolo_model  = YOLO(tmp_path)
        class_names = yolo_model.names
        print("YOLO model loaded; class names:", class_names)

    return yolo_model, class_names

def process_image(bucket: str, key: str):
    """
    1. Download the image (uploads/<filename>.jpg/.png) from S3 to /tmp
    2. Use YOLO to perform image reasoning (extract bird counts)
    3. Write the results to the DynamoDB main table and GSI
    """
    # Only process .jpg/.jpeg/.png
    lower = key.lower()
    if not (lower.endswith(".jpg") or lower.endswith(".jpeg") or lower.endswith(".png")):
        print("Skip non-image files:", key)
        return

    # Download to /tmp
    filename = os.path.basename(key)
    local_path = f"/tmp/{filename}"
    s3_client.download_file(bucket, key, local_path)
    print("Downloaded image to", local_path)

    # Load the model and perform inference
    model, names = load_yolo_model()
    img = cv2.imread(local_path)
    if img is None:
        print("ERROR: Unable to read image", local_path)
        return

    result = model(img)[0]
    cls_ids = result.boxes.cls.cpu().numpy()
    confs   = result.boxes.conf.cpu().numpy()

    # Add up the number of times each bird species appears
    counts = {}
    for cid, conf in zip(cls_ids, confs):
        if conf < 0.5:
            continue
        bird = names.get(int(cid), str(cid))
        counts[bird] = counts.get(bird, 0) + 1

    print(f"[Image] Detected tags for {filename}: {counts}")

    # DynamoDB Write
    s3_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{s3_url}"
    thumbnail_s3 = f"s3://{bucket}/thumbnails/{filename}"

    # Main table item
    metadata_item = {
        "PK": {"S": pk},
        "SK": {"S": "METADATA"},
        "FileType": {"S": "image"},
        "S3ThumbnailUrl": {"S": thumbnail_s3},
        "DetectedTags": {
            "M": { b: {"N": str(c)} for b, c in counts.items() }
        }
    }
    print("Writing metadata item:", metadata_item)
    dynamodb.put_item(TableName=DDB_TABLE, Item=metadata_item)

    # GSI index item (TAG#<bird> → FILE#<s3_url>)
    for bird, cnt in counts.items():
        gsi_item = {
            "PK": {"S": f"TAG#{bird}"},
            "SK": {"S": pk},
            "BirdCountInFile": {"N": str(cnt)}
        }
        print("Writing GSI item:", gsi_item)
        dynamodb.put_item(TableName=DDB_TABLE, Item=gsi_item)

def process_video(bucket: str, key: str):
    """
    1. Download the video (uploads/<filename>.mp4) from S3 to /tmp
    2. Perform YOLO inference frame by frame, but instead of summing across frames,
       for each bird species keep the maximum count seen in any single frame.
    3. Write the max-per-frame results to DynamoDB main table and GSI.
    """
    lower = key.lower()
    if not lower.endswith(".mp4"):
        print("Skip non-video files:", key)
        return

    filename = os.path.basename(key)
    local_path = f"/tmp/{filename}"
    s3_client.download_file(bucket, key, local_path)
    print("Downloaded video to", local_path)

    cap = cv2.VideoCapture(local_path)
    if not cap.isOpened():
        print("ERROR: Unable to open video", local_path)
        return

    model, names = load_yolo_model()

    # Used to record the maximum value of each species in a single frame
    max_counts = {}
    frame_idx = 0

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frame_idx += 1

        result = model(frame)[0]
        cls_ids = result.boxes.cls.cpu().numpy()
        confs   = result.boxes.conf.cpu().numpy()

        # First count the number of times each bird appears in this frame
        per_frame = {}
        for cid, conf in zip(cls_ids, confs):
            if conf < 0.5:
                continue
            bird = names.get(int(cid), str(cid))
            per_frame[bird] = per_frame.get(bird, 0) + 1

        # Overall max_counts: Take the historical maximum value for each bird
        for bird, cnt in per_frame.items():
            prev = max_counts.get(bird, 0)
            max_counts[bird] = cnt if cnt > prev else prev

    cap.release()
    print(f"[Video] Processed {frame_idx} frames, max-per-frame tags: {max_counts}")

    # Write DynamoDB
    s3_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{s3_url}"

    metadata_item = {
        "PK": {"S": pk},
        "SK": {"S": "METADATA"},
        "FileType": {"S": "video"},
        "DetectedTags": {
            "M": { b: {"N": str(c)} for b, c in max_counts.items() }
        }
    }
    print("Writing metadata item:", metadata_item)
    dynamodb.put_item(TableName=DDB_TABLE, Item=metadata_item)

    for bird, cnt in max_counts.items():
        gsi_item = {
            "PK": {"S": f"TAG#{bird}"},
            "SK": {"S": pk},
            "BirdCountInFile": {"N": str(cnt)}
        }
        print("Writing GSI item:", gsi_item)
        dynamodb.put_item(TableName=DDB_TABLE, Item=gsi_item)

def lambda_handler(event, context):
    """
    1. Receive the S3 'Object Created' event from EventBridge
    2. Parse the bucket name and key from event["detail"]
    3. If it is .jpg/.png with the upload prefix, call process_image
    4. If it is .mp4, call process_video
    5. Skip the others
    """
    print("Received EventBridge event:", json.dumps(event))
    detail = event.get("detail", {})
    bucket = detail.get("bucket", {}).get("name")
    key    = detail.get("object", {}).get("key")

    if bucket is None or key is None:
        print("Invalid event format, missing bucket or key.")
        return {"statusCode": 400, "message": "Invalid event"}

    # Only handles uploads/ prefix
    if not key.startswith("uploads/"):
        print("Key does not start with 'uploads/', skipping:", key)
        return {"statusCode": 200, "message": "Irrelevant prefix"}

    lower = key.lower()
    try:
        # If it is an image suffix
        if lower.endswith((".jpg", ".jpeg", ".png")):
            process_image(bucket, key)
        # If the video suffix is
        elif lower.endswith(".mp4"):
            process_video(bucket, key)
        else:
            print("Unsupported file type, skipping:", key)
    except Exception as e:
        print("lambda_handler Error:", str(e))
        return {"statusCode": 500, "message": str(e)}

    return {"statusCode": 200, "message": f"Processed file {key}"}
