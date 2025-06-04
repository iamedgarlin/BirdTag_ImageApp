import os
import json
import tempfile
import subprocess
import boto3
from urllib.parse import unquote_plus
from datetime import datetime

# YOLO (image reasoning) related
from ultralytics import YOLO

# Supervision is used to process inference results into detections
import supervision as sv

# OpenCV is used to read images
import cv2 as cv

# The core module of BirdNET-Analyzer (audio inference), called via CLI
# CLI see implementation in birdnet_analyzer/cli.py, using "birdnet-analyze" subcommand
# Here just execute birdnet-analyze to get JSON output
# See birdnet_analyzer/analyze/cli.py for details
CLI_CMD = "/var/task/vendor/bin/birdnet-analyze"

# AWS Client
s3_client = boto3.client('s3')
dynamodb_client = boto3.client('dynamodb')

# Read from environment variables
TABLE_NAME = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaFiles')
MIN_CONFIDENCE = float(os.environ.get('MIN_CONFIDENCE', '0.25'))

# Model file path (relative to /var/task)
YOLO_MODEL_PATH = os.environ.get('YOLO_MODEL_PATH', '/var/task/bird_detection/model.pt')
# The default model path of BirdNET-Analyzer will be automatically loaded by CLI, so only the output path is passed in here.

def lambda_handler(event, context):
    """
    Lambda entry, for S3 ObjectCreated event:
   - If the uploaded file is an image (jpg/jpeg/png), call run_image_inference()
   - If the uploaded file is an audio (wav/mp3/flac/ogg/m4a/aac), call run_audio_inference()
   The inference result is written to DynamoDB: Main Item + GSI Item (TAG#<species>).
    """
    print("Event received:", json.dumps(event))
    try:
        for record in event.get('Records', []):
            bucket = record['s3']['bucket']['name']
            key = unquote_plus(record['s3']['object']['key'])

            ext = key.lower().split('.')[-1]
            if ext in ['jpg', 'jpeg', 'png']:
                print(f"Starting image inference for {bucket}/{key}")
                run_image_inference(bucket, key)
            elif ext in ['wav', 'mp3', 'flac', 'ogg', 'm4a', 'aac']:
                print(f"Starting audio inference for {bucket}/{key}")
                run_audio_inference(bucket, key)
            else:
                print(f"Unsupported file type, skipping: {key}")

        return {
            'statusCode': 200,
            'body': json.dumps('Lambda execution finished')
        }
    except Exception as e:
        print(f"Error in lambda_handler: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps(f"Error: {str(e)}")
        }


def run_image_inference(bucket, key):
    """
    1. Download images from S3 to /tmp/<random file>
    2. Use ultralytics YOLO model for inference
    3. Extract labels + quantities
    4. Write to DynamoDB (Main item + GSI items)
    """
    # 1. Download to a temporary file
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        local_path = tmp.name
    s3_client.download_file(bucket, key, local_path)
    print(f"Downloaded image to {local_path}")

    # 2. Load the YOLO model and perform inference
    try:
        model = YOLO(YOLO_MODEL_PATH)
        result = model(local_path)[0]
        # ultralytics returns result.boxes.cls(Tensor), .conf(Tensor)
        class_dict = model.names
    except Exception as ex:
        print(f"YOLO model load or inference failed: {ex}")
        return

    # 3. Count the number of occurrences of each category (confidence > MIN_CONFIDENCE)
    detected = {}
    try:
        cls_ids = result.boxes.cls.cpu().numpy().astype(int)
        confs   = result.boxes.conf.cpu().numpy()
        for cls_id, conf in zip(cls_ids, confs):
            if conf >= MIN_CONFIDENCE:
                name = class_dict[cls_id]
                detected[name] = detected.get(name, 0) + 1
        print(f"Image inference result for {key}: {detected}")
    except Exception as ex:
        print(f"Error parsing YOLO results: {ex}")
        detected = {}

    # 4. Writing to DynamoDB
    put_to_dynamodb(bucket, key, "image", detected, thumbnail_url="")


def run_audio_inference(bucket, key):
    """
    1. Download audio from S3 to /tmp/<random file>
    2. Call BirdNET-Analyzer CLI (birdnet-analyze) to output JSON
    3. Extract common_name and count from JSON
    4. Write to DynamoDB (Main item + GSI items)
    """
    # 1. download
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        local_path = tmp.name
    s3_client.download_file(bucket, key, local_path)
    print(f"Downloaded audio to {local_path}")

    # 2. 调用 birdnet-analyze CLI，输出临时 JSON 文件
    #    CLI 格式：birdnet-analyze -i <输入音频> -o <输出JSON路径> --min_conf <MIN_CONFIDENCE>
    out_json = local_path + ".json"
    cmd = [
        CLI_CMD,
        "-i", local_path,
        "-o", out_json,
        "--min_conf", str(MIN_CONFIDENCE)
    ]
    try:
        # 注意：CLI_CMD 一般会是 "/var/task/vendor/bin/birdnet-analyze"
        subprocess.run(cmd, check=True)
        print(f"BirdNET-Analyzer CLI finished, output: {out_json}")
    except Exception as ex:
        print(f"Error running BirdNET-Analyzer CLI: {ex}")
        return

    # 3. 读取 JSON，统计 common_name 次数
    detected = {}
    try:
        with open(out_json, 'r', encoding='utf-8') as f:
            analysis = json.load(f)
        # BirdNET-Analyzer JSON 结构示例（部分）：
        # {
        #   "analysis_rate": 1.0,
        #   "units": [ { "common_name": "American Robin", "confidence": 0.56, ...}, ... ],
        #   ...
        # }
        for unit in analysis.get("units", []):
            name = unit.get("common_name")
            if name:
                detected[name] = detected.get(name, 0) + 1
        print(f"Audio inference result for {key}: {detected}")
    except Exception as ex:
        print(f"Error reading/parsing BirdNET JSON: {ex}")
        detected = {}

    # 4. 写入 DynamoDB
    put_to_dynamodb(bucket, key, "audio", detected, thumbnail_url="")


def put_to_dynamodb(bucket, key, file_type, detected_map, thumbnail_url=""):
    """
    Write the inference results of a file to DynamoDB:
    - Main record (PK="FILE#s3://bucket/key", SK="METADATA")
    - If there is a bird in detected_map, insert the GSI index record (PK="TAG#<name>", SK="FILE#s3://bucket/key")
    """
    file_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{file_url}"
    sk = "METADATA"
    timestamp = datetime.utcnow().isoformat()

    # 构造 DetectedTags Map (DynamoDB 格式)
    tags_map = {}
    for name, count in detected_map.items():
        # 计数要用 Number 类型
        tags_map[name] = {"N": str(count)}

    item = {
        "PK":             {"S": pk},
        "SK":             {"S": sk},
        "FileType":       {"S": file_type},
        "OriginalUrl":    {"S": f"https://{bucket}.s3.amazonaws.com/{key}"},
        "ThumbnailUrl":   {"S": thumbnail_url or ""},
        "DetectedTags":   {"M": tags_map},
        "UploadTimestamp": {"S": timestamp}
    }

    try:
        dynamodb_client.put_item(TableName=TABLE_NAME, Item=item)
        print(f"Main record written to DynamoDB for {file_url}")
    except Exception as e:
        print(f"Error writing main record to DynamoDB: {e}")

    # 写 GSI 项：如果没有任何标签（detected_map 为空），则可跳过
    for name, count in detected_map.items():
        gsi_item = {
            "PK":              {"S": f"TAG#{name}"},
            "SK":              {"S": pk},
            "BirdCountInFile": {"N": str(count)}
        }
        try:
            dynamodb_client.put_item(TableName=TABLE_NAME, Item=gsi_item)
            print(f"GSI record written: TAG#{name} -> {pk}")
        except Exception as e:
            print(f"Error writing GSI record for TAG#{name}: {e}")
