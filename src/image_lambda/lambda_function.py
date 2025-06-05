import os
import json
import boto3
import cv2 as cv
from ultralytics import YOLO
from urllib.parse import unquote_plus

# S3 / DynamoDB Client
s3_client = boto3.client('s3')
dynamodb   = boto3.client('dynamodb')

# Read the DynamoDB table name from the environment variable
# If not set in the Lambda console, the default "BirdMediaFiles" is used
DDB_TABLE = os.environ.get("DDB_TABLE", "BirdMediaFiles")

# The location where the model is stored on S3
MODEL_S3_BUCKET = "birdtag-uploads-group1"
MODEL_S3_KEY    = "models/model.pt"  # The model is also uploaded to S3: birdtag-uploads-group1/models/model.pt

# Model and category dictionary, only loaded at the first cold start
yolo_model  = None
class_names = None

def load_yolo_model():
    """
    If /tmp/model.pt does not exist, download it from S3;
    Then load it into memory once using YOLO(local) and reuse it later.
    """
    global yolo_model, class_names

    if yolo_model is None:
        tmp_model_path = "/tmp/model.pt"

        if not os.path.exists(tmp_model_path):
            print("Model not found in /tmp; Starting download from S3...")
            # Download from S3 to /tmp/model.pt
            s3_client.download_file(MODEL_S3_BUCKET, MODEL_S3_KEY, tmp_model_path)
            print("Model has been downloaded to", tmp_model_path)
        else:
            print("Local cache existence model:", tmp_model_path)

        # Loading with Ultralytics YOLO
        yolo_model  = YOLO(tmp_model_path)
        class_names = yolo_model.names
        print("YOLO model loaded; category dictionary:", class_names)

    return yolo_model, class_names

def extract_bird_counts_from_image(image_path, conf_thresh=0.5):
    """
    On Lambda, perform inference on local images:
    1. cv.imread reads
    2. yolo_model(img)[0] gets Results
    3. result.boxes.cls / result.boxes.conf gets the class_id and confidence of each box
    4. Filter out confidence < conf_thresh, and then count class_id
    Return: { "Crow": 2, "Sparrow": 1, ... } Such dictionary mapping
    """
    model, names = load_yolo_model()

    img = cv.imread(image_path)
    if img is None:
        print(f"Unable to read local image:{image_path}")
        return {}

    result = model(img)[0]
    cls_ids = result.boxes.cls.cpu().numpy() 
    confs   = result.boxes.conf.cpu().numpy()

    counts = {}
    for cid, conf in zip(cls_ids, confs):
        if conf < conf_thresh:
            continue
        bird = names.get(int(cid), str(cid))
        counts[bird] = counts.get(bird, 0) + 1

    return counts

def lambda_handler(event, context):
    """
    1. Get the bucket & key from the event passed in by EventBridge
    2. If the key is not a .jpg/.png in the upload directory (uploads/), skip it
    3. Otherwise download from S3 to /tmp/{basename(key)}
    4. Call extract_bird_counts_from_image for inference and get the {bird: count} dictionary
    5. Write the result to DynamoDB:
    - Main table record (PK="FILE#s3://{bucket}/{key}", SK="METADATA"), fields include FileType, S3ThumbnailUrl, DetectedTags(M map)
    - For each (bird, count), write a GSI entry (PK="TAG#{bird}", SK="FILE#s3://{bucket}/{key}", BirdCountInFile=count)
    """
    try:
        print("Receive an EventBridge event:", json.dumps(event))
        detail = event.get("detail", {})

        bucket = detail["bucket"]["name"]
        key    = detail["object"]["key"]
        print(f"S3 Object Changes:bucket={bucket}，key={key}")

        # Only process images under "uploads/"
        if not key.startswith("uploads/"):
            print("Key is not in the uploads/ prefix, skip:", key)
            return {"statusCode": 200, "message": "Irrelevant prefix, skip"}

        lower_key = key.lower()
        if not lower_key.endswith((".jpg", ".jpeg", ".png")):
            print("Not an image suffix, skip:", key)
            return {"statusCode": 200, "message": "Non-image type, skip"}

        # Download from S3 to Lambda local /tmp
        filename = os.path.basename(key)
        tmp_path = f"/tmp/{filename}"
        print(f"Start downloading:s3://{bucket}/{key} → {tmp_path}")
        s3_client.download_file(bucket, key, tmp_path)

        # YOLO Inference
        detected_tags = extract_bird_counts_from_image(tmp_path, conf_thresh=0.5)
        print(f"[Reasoning results] {tmp_path} Tags detected in:{detected_tags}")

        # DynamoDB 
        s3_url = f"s3://{bucket}/{key}"
        pk     = f"FILE#{s3_url}"
        # Thumbnail path (assuming you already have thumbnails Lambda generated to thumbnails/
        thumbnail_s3_url = f"s3://{bucket}/thumbnails/{filename}"

        # 1）Metadata
        metadata_item = {
            "PK": {"S": pk},
            "SK": {"S": "METADATA"},
            "FileType": {"S": "image"},
            "S3ThumbnailUrl": {"S": thumbnail_s3_url},
            "DetectedTags": {
                "M": { bird: {"N": str(count)} for bird, count in detected_tags.items() }
            }
        }
        print("Write main table entry (METADATA):", metadata_item)
        dynamodb.put_item(TableName=DDB_TABLE, Item=metadata_item)

        # 2）Give GSI a record: For each (bird, count), write a row
        for bird, count in detected_tags.items():
            gsi_item = {
                "PK": {"S": f"TAG#{bird}"},
                "SK": {"S": pk},
                "BirdCountInFile": {"N": str(count)}
            }
            print("Write a GSI index entry:", gsi_item)
            dynamodb.put_item(TableName=DDB_TABLE, Item=gsi_item)

        return {"statusCode": 200, "message": f"Successfully processed {s3_url}，Label{detected_tags}"}

    except Exception as e:
        print("lambda_handler Error:", str(e))
        return {"statusCode": 500, "message": str(e)}
