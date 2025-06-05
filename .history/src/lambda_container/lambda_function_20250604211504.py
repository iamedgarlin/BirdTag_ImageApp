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
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN", "")

dynamodb = boto3.client("dynamodb")
sns      = boto3.client("sns")
s3       = boto3.client("s3")

# Preload the YOLO model (only done once during Cold Start)
YOLO_MODEL_PATH = "./model.pt"
try:
    yolo_model = YOLO(YOLO_MODEL_PATH)
except Exception as e:
    print(f"[Error] Unable to load YOLO model {YOLO_MODEL_PATH}：{e}")
    yolo_model = None


def detect_birds_in_image(bucket: str, key: str) -> list:
    """
    Download the image from S3 (bucket/key) and detect birds using the YOLO model.
    Return a list of bird_name, with each detection instance with a confidence score >= 0.5 recorded once and the number of detections counted later.
    """
    try:
        resp = s3.get_object(Bucket=bucket, Key=key)
        img_bytes = resp["Body"].read()
        arr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            print(f"[Warning] Unable to read image s3://{bucket}/{key}")
            return []

        result = yolo_model(img)[0]
        bird_list = []
        class_dict = yolo_model.names
        if result.boxes is not None:
            for cls_id, conf in zip(result.boxes.cls, result.boxes.conf):
                if float(conf) >= 0.5:
                    bird_list.append(class_dict[int(cls_id)])
        return bird_list

    except Exception as e:
        print(f"[Error] detect_birds_in_image failed：{e}\n{traceback.format_exc()}")
        return []


def detect_birds_in_audio(bucket: str, key: str) -> dict:
    """
    Download the audio from S3 (bucket/key) and use BirdNET-Analyzer analyze() to identify the bird species.
    Returns a dictionary of {species_name: count} (count can be either int or str).
    """
    try:
        local_path = "/tmp/temp_audio_file"
        s3.download_file(bucket, key, local_path)
        birdnet_res = birdnet_analyze(local_path)
        return birdnet_res.get("detected_species_counts", {})
    except Exception as e:
        print(f"[Error] detect_birds_in_audio 出错：{e}\n{traceback.format_exc()}")
        return {}


def put_metadata_and_gsi(file_url: str, file_type: str, detected_tags: dict):
    """
    Write two types of records to DynamoDB:
    1. Main file Metadata Item: PK="FILE#<file_url>", SK="METADATA"; Attributes: FileType, DetectedTags(Map), UploadTimestamp
    2. For each detected_tag, write a GSI Item: PK="TAG#<species>", SK="FILE#<file_url>", BirdCountInFile=<count>
    """
    pk = f"FILE#{file_url}"
    sk_meta = "METADATA"

    # structure DetectedTags Map：{ species: {"N": "<count>"} }
    tag_map = {}
    for sp, cnt in detected_tags.items():
        cnt_int = int(cnt) if isinstance(cnt, (int, str)) else 0
        if cnt_int > 0:
            tag_map[sp] = {"N": str(cnt_int)}

    # UploadTimestamp Fill in the current ISO string
    now_iso = boto3.utils.parse_timestamp(boto3.utils.get_service_module("dynamodb").Timestamp()).isoformat()

    # Write the main metadata item
    try:
        dynamodb.put_item(
            TableName=TABLE_NAME,
            Item={
                "PK": {"S": pk},
                "SK": {"S": sk_meta},
                "FileType": {"S": file_type},
                "DetectedTags": {"M": tag_map},
                "UploadTimestamp": {"S": now_iso}
            }
        )
    except Exception as e:
        print(f"[Error] 写入 Metadata Item 失败：{e}\n{traceback.format_exc()}")
        raise

    # Writing GSI Index Entries
    for sp, cnt_struct in tag_map.items():
        try:
            dynamodb.put_item(
                TableName=TABLE_NAME,
                Item={
                    "PK": {"S": f"TAG#{sp}"},
                    "SK": {"S": pk},
                    "BirdCountInFile": {"N": cnt_struct["N"]}
                }
            )
        except Exception as e:
            print(f"[Error] Write GSI Item(TAG#{sp}) failed：{e}\n{traceback.format_exc()}")
            # GSI write fails without throwing an error and continues to process other tags


def publish_sns_notification(file_url: str, detected_tags: dict):
    """
    After identification is completed, an email is sent via SNS to notify the user. The message format can contain file_url and detected_tags information.
    """
    if not SNS_TOPIC_ARN:
        print("[Warning] SNS_TOPIC_ARN Not configured, skip sending notification")
        return

    try:
        msg = {
            "fileUrl": file_url,
            "detectedTags": detected_tags
        }
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Message=json.dumps(msg),
            Subject=f"[BirdTag] File marked：{file_url}"
        )
    except Exception as e:
        print(f"[Error] SNS publishing failed：{e}\n{traceback.format_exc()}")
        # No error is thrown when publishing fails to avoid affecting the main process


def handler_s3_event(event):
    """
    Handles S3 ObjectCreated triggers. Each record contains bucket/name.
    Automatically triggered after the frontend uploads to S3. Writes to DynamoDB and sends SNS notifications after recognition is completed.
    """
    results = []
    try:
        for record in event.get("Records", []):
            bucket = record["s3"]["bucket"]["name"]
            key    = record["s3"]["object"]["key"]
            file_url = f"s3://{bucket}/{key}"
            ext = key.lower().split(".")[-1]

            if ext in ["jpg", "jpeg", "png"]:
                bird_list = detect_birds_in_image(bucket, key)
                # Statistical quantity
                tag_counts = {}
                for b in bird_list:
                    tag_counts[b] = tag_counts.get(b, 0) + 1
                # Write DynamoDB
                put_metadata_and_gsi(file_url, "image", tag_counts)
                # Send SNS notification
                publish_sns_notification(file_url, tag_counts)
                results.append({"url": file_url, "status": "success", "tags": tag_counts})

            elif ext in ["wav", "flac", "mp3"]:
                tag_counts = detect_birds_in_audio(bucket, key)
                put_metadata_and_gsi(file_url, "audio", tag_counts)
                publish_sns_notification(file_url, tag_counts)
                results.append({"url": file_url, "status": "success", "tags": tag_counts})

            else:
                # Video or other formats are not currently supported for labeling
                results.append({
                    "url": file_url,
                    "status": "ignored",
                    "message": f"Unsupported extension: {ext}"
                })

        return {"statusCode": 200, "body": json.dumps({"result": results})}

    except Exception as e:
        print(f"[Error] handler_s3_event 异常：{e}\n{traceback.format_exc()}")
        # Still return 200, so that S3 thinks the event has been processed
        return {"statusCode": 200, "body": json.dumps({"message": "Error processing some records"})}


def lambda_handler(event, context):
    """
    The Lambda entry only handles S3-triggered scenarios (triggered after the frontend uploads a file to S3).
    """
    print(f"[Info] Received event: {json.dumps(event)}")
    if event.get("Records") and "s3" in event["Records"][0]:
        return handler_s3_event(event)
    else:
        print("[Warning] Non-S3 triggering event, ignored")
        return {"statusCode": 200, "body": json.dumps({"message": "Ignored non-S3 event"})}
