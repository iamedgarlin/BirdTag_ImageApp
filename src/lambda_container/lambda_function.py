import os
import json
import boto3
import traceback

from ultralytics import YOLO
import cv2
import numpy as np
from birdnet_analyzer.audio import analyze as birdnet_analyze

# Read DynamoDB table name and SNS Topic ARN from environment variables
TABLE_NAME    = os.getenv("DYNAMODB_TABLE_NAME", "BirdMediaFiles")
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN")

dynamodb = boto3.client("dynamodb")
sns      = boto3.client("sns")
s3       = boto3.client("s3")

# Preload the YOLO model
YOLO_MODEL_PATH = "./model.pt"
try:
    yolo_model = YOLO(YOLO_MODEL_PATH)
except Exception:
    yolo_model = None

def detect_birds_in_image(s3_bucket, s3_key):
    try:
        resp = s3.get_object(Bucket=s3_bucket, Key=s3_key)
        img_bytes = resp["Body"].read()
        nparr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if img is None:
            return []

        results = yolo_model(img)[0]
        bird_list = []
        for cls_id, conf in zip(results.boxes.cls, results.boxes.conf):
            if float(conf) >= 0.5:
                bird_list.append(yolo_model.names[int(cls_id)])
        return bird_list

    except Exception:
        return []

def detect_birds_in_audio(s3_bucket, s3_key):
    try:
        local_path = "/tmp/temp_audio_file"
        s3.download_file(s3_bucket, s3_key, local_path)
        result = birdnet_analyze(local_path)
        return result.get("detected_species_counts", {})
    except Exception:
        return {}

def put_metadata_and_gsi(file_url, file_type, detected_tags):
    pk = f"FILE#{file_url}"
    sk_metadata = "METADATA"
    # DetectedTags map
    tag_map = {species: {"N": str(int(cnt))} for species, cnt in detected_tags.items() if int(cnt) > 0}

    now_iso = boto3.utils.parse_timestamp(
        boto3.utils.get_service_module("dynamodb").Timestamp()
    ).isoformat()
    # Metadata Item
    dynamodb.put_item(
        TableName=TABLE_NAME,
        Item={
            "PK": {"S": pk},
            "SK": {"S": sk_metadata},
            "FileType": {"S": file_type},
            "DetectedTags": {"M": tag_map},
            "UploadTimestamp": {"S": now_iso},
        }
    )
    # GSI Items
    for species, cnt_struct in tag_map.items():
        dynamodb.put_item(
            TableName=TABLE_NAME,
            Item={
                "PK": {"S": f"TAG#{species}"},
                "SK": {"S": pk},
                "BirdCountInFile": {"N": cnt_struct["N"]}
            }
        )

def publish_sns_notification(file_url, detected_tags):
    if not SNS_TOPIC_ARN:
        return
    message = {"file_url": file_url, "tags": detected_tags}
    sns.publish(
        TopicArn=SNS_TOPIC_ARN,
        Message=json.dumps(message),
        Subject="BirdTag 系统：文件自动打标完成"
    )

def handler_s3_event(event):
    results = []
    try:
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]
        file_url = f"s3://{bucket}/{key}"
        ext = key.lower().split(".")[-1]

        if ext in ["jpg", "jpeg", "png"]:
            tags_list = detect_birds_in_image(bucket, key)
            tag_counts = {}
            for t in tags_list:
                tag_counts[t] = tag_counts.get(t, 0) + 1
            file_type = "image"
            put_metadata_and_gsi(file_url, file_type, tag_counts)
            publish_sns_notification(file_url, tag_counts)
            results.append({"url": file_url, "status": "success", "tags": tag_counts})

        elif ext in ["wav", "flac", "mp3"]:
            tag_counts = detect_birds_in_audio(bucket, key)
            file_type = "audio"
            put_metadata_and_gsi(file_url, file_type, tag_counts)
            publish_sns_notification(file_url, tag_counts)
            results.append({"url": file_url, "status": "success", "tags": tag_counts})

        else:
            results.append({"url": file_url, "status": "ignored", "message": f"Unsupported extension: {ext}"})

        return {"statusCode": 200, "body": json.dumps({"result": results})}

    except Exception:
        return {"statusCode": 500, "body": json.dumps({"message": "Internal server error"})}

def lambda_handler(event, context):
    if event.get("Records") and "s3" in event["Records"][0]:
        return handler_s3_event(event)
    else:
        return {"statusCode": 400, "body": json.dumps({"message": "Unsupported event source"})}
