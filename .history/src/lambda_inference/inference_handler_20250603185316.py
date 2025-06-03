# inference_handler.py

import os
import json
import boto3
from datetime import datetime
import torch

# ——— 1. DynamoDB table name & region ———
REGION_NAME = os.getenv("AWS_REGION", "us-east-1")
TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "BirdMediaFiles")

# ——— 2. Initialize the AWS client ———
s3 = boto3.client("s3", region_name=REGION_NAME)
dynamodb = boto3.client("dynamodb", region_name=REGION_NAME)

# ——— 3. Model loading (globally loaded only once) ———
# 模型权重放在 models/model.pt
MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "model.pt")
try:
    # Use ultralytics hub to load, or you can change to torch.load(MODEL_PATH)
    yolo_model = torch.hub.load('ultralytics/yolov5', 'custom', path=MODEL_PATH, force_reload=False)
except Exception as e:
    print("Model loading failed: ", e)
    yolo_model = None

# ——— 4. Auxiliary function: image reasoning, return label → quantity ———
def infer_image_simplified(local_path, conf_threshold=0.5):
    """
    Use YOLO to do inference on the image and return a dict with the key being the bird name 
    and the value being the number of occurrences (int).
    """
    if yolo_model is None:
        return {}

    results = yolo_model(local_path)
    tags_count = {}
    # results.xyxy[0] 中每行是 [x1, y1, x2, y2, confidence, class]
    for *box, conf, cls in results.xyxy[0].cpu().numpy():
        if conf < conf_threshold:
            continue
        label = yolo_model.names[int(cls)]
        tags_count[label] = tags_count.get(label, 0) + 1
    return tags_count

# ——— 5. Auxiliary function: video inference, take the first 150 frames for statistics ———
def infer_video_simplified(local_path, conf_threshold=0.5, max_frames=150):
    """
    Use YOLO to infer the video frame by frame, only count the first max_frames frames, 
    and return label → number of occurrences (int).
    """
    if yolo_model is None:
        return {}

    import cv2
    cap = cv2.VideoCapture(local_path)
    tags_count = {}
    frame_count = 0

    while cap.isOpened() and frame_count < max_frames:
        ret, frame = cap.read()
        if not ret:
            break
        frame_count += 1
        results = yolo_model(frame)
        for *box, conf, cls in results.xyxy[0].cpu().numpy():
            if conf < conf_threshold:
                continue
            label = yolo_model.names[int(cls)]
            tags_count[label] = tags_count.get(label, 0) + 1

    cap.release()
    return tags_count

# ——— 6. Auxiliary function: audio reasoning (example: here only open_audio_file is called) ———
def infer_audio_simplified(local_path):
    """
    Currently, we only demonstrate how to call birdnet_analyzer.audio to open an audio file.
    Later, we need to call the real identification function in the birdnet_analyzer.analyze subpackage.
    Return a dict with the key being the bird name and the value being the number of occurrences (fixed dummy_tag in the example). 
    """
    try:
        from birdnet_analyzer.audio import open_audio_file
        sig, rate = open_audio_file(local_path, sample_rate=48000, offset=0.0, duration=None)
        # TODO: 这里替换为真正的 BirdNET-Analyzer 推理逻辑。
        return {"dummy_tag": 1}
    except Exception as e:
        print("音频推理失败：", e)
        return {}

# ——— 7. Main function ———
def lambda_handler(event, context):
    """
    Triggered when a new object is created in the "uploads/" directory under S3:
    1. Download the file to /tmp
    2. Call the corresponding inference function (image/video/audio)
    3. Write to the DynamoDB main table (PK=FILE#<S3_url>, SK=METADATA, FileType, S3ThumbnailUrl(image), DetectedTags, UploadTimestamp)
    4. Write GSI for each tag (PK=TAG#<tag>, SK=FILE#<S3_url>, BirdCountInFile=<number>)
    """

    # —— 7.1 Parsing S3 Events —— 
    try:
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]
    except Exception as e:
        print("Unable to parse S3 event:", e)
        return {"statusCode": 400, "body": "Bad S3 event"}

    # —— 7.2 Only process files under uploads/ —— 
    if not key.startswith("uploads/"):
        print(f"Skip objects not under uploads/: {key}")
        return {"statusCode": 200, "body": "Skip non-uploads key"}

    # —— 7.3 Download the file to /tmp —— 
    local_filename = os.path.basename(key)
    local_path = f"/tmp/{local_filename}"
    try:
        s3.download_file(bucket, key, local_path)
    except Exception as e:
        print("Failed to download the file:", e)
        return {"statusCode": 500, "body": "S3 download error"}

    # —— 7.4 Determine the type and infer based on the extension —— 
    ext = local_filename.lower().split(".")[-1]
    if ext in ["jpg", "jpeg", "png"]:
        file_type = "image"
        tags_count = infer_image_simplified(local_path, conf_threshold=0.5)
    elif ext in ["mp4", "mov", "avi", "mkv"]:
        file_type = "video"
        tags_count = infer_video_simplified(local_path, conf_threshold=0.5)
    elif ext in ["wav", "mp3", "flac"]:
        file_type = "audio"
        tags_count = infer_audio_simplified(local_path)
    else:
        print(f"Unsupported file types:{ext}")
        file_type = "unknown"
        tags_count = {}

    # —— 7.5 Construct DynamoDB main table Item —— 
    s3_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{s3_url}"
    sk = "METADATA"

    # 7.5.1 DetectedTags: Map<String, Map<N>>  Format
    detected_tags_map = {}
    for tag, count in tags_count.items():
        # DynamoDB expects numeric types to be represented as strings
        detected_tags_map[tag] = {"N": str(count)}

    # 7.5.2 If it is an image, prepare the thumbnail URL
    thumbnail_url = None
    if file_type == "image":
        # Convention: Thumbnails are placed in the thumbnails/ directory of the same bucket
        thumb_key = key.replace("uploads/", "thumbnails/")
        thumbnail_url = f"s3://{bucket}/{thumb_key}"

    # 7.5.3 UploadTimestamp，ISO 8601 UTC
    upload_ts = datetime.utcnow().replace(microsecond=0).isoformat() + "Z"

    # 7.5.4 Organize the main table attributes to be written
    item = {
        "PK": {"S": pk},
        "SK": {"S": sk},
        "FileType": {"S": file_type},
        "DetectedTags": {"M": detected_tags_map},
        "UploadTimestamp": {"S": upload_ts}
    }
    if thumbnail_url:
        item["S3ThumbnailUrl"] = {"S": thumbnail_url}

    # If there is a UserId, get it from the event or environment variable and pass it in

    # 7.5.5 Write to main table
    try:
        dynamodb.put_item(TableName=TABLE_NAME, Item=item)
        print(f"The main table is inserted successfully: {pk}")
    except Exception as e:
        print("Failed to write to the main table: ", e)

    # —— 7.6 Write GSI index items for each tag ——
    # GSI structure: PK="TAG#<tag>", SK="FILE#<s3_url>", BirdCountInFile=<number>
    for tag, count in tags_count.items():
        tag_pk = f"TAG#{tag}"
        try:
            dynamodb.put_item(
                TableName=TABLE_NAME,
                Item={
                    "PK": {"S": tag_pk},
                    "SK": {"S": pk},
                    "BirdCountInFile": {"N": str(count)}
                }
            )
            print(f"GSI Insert Successful: {tag_pk} -> {pk} ({count})")
        except Exception as e:
            print(f"GSI write failed (tag={tag}, file={pk}): ", e)

    return {
        "statusCode": 200,
        "body": json.dumps({
            "message": "Inference done",
            "DetectedTags": tags_count
        })
    }
