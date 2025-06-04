# src/lambda_inference/inference_handler.py

import os
import json
import tempfile
import boto3
from urllib.parse import unquote_plus
from datetime import datetime

# YOLO 图像推理模块
from bird_detection.birds_detection import image_prediction

# BirdNET-Analyzer 核心推理
from birdnet_analyzer.audio import open_audio_file
from birdnet_analyzer.analyzer import Analyzer, Recording

# 初始化 AWS 客户端
s3_client = boto3.client('s3')
dynamodb_client = boto3.client('dynamodb')

# 环境变量
DDB_TABLE = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaFiles')
BIRDNET_MIN_CONF = float(os.environ.get('MIN_CONFIDENCE', '0.25'))
YOLO_MODEL_PATH = os.environ.get('YOLO_MODEL_PATH', '/var/task/bird_detection/model.pt')

def lambda_handler(event, context):
    """
    Lambda 入口：处理 S3 ObjectCreated 事件
    - 如果文件后缀为 .jpg/.jpeg/.png，走图像推理（YOLO）
    - 如果文件后缀为 .wav/.mp3/.flac/.ogg/.m4a/.aac，走音频推理（BirdNET-Analyzer）
    最终结果写入 DynamoDB
    """
    try:
        for record in event.get('Records', []):
            bucket = record['s3']['bucket']['name']
            key = unquote_plus(record['s3']['object']['key'])
            lower_key = key.lower()
            if lower_key.endswith(('.jpg', '.jpeg', '.png')):
                process_image(bucket, key)
            elif lower_key.endswith(('.wav', '.mp3', '.flac', '.ogg', '.m4a', '.aac')):
                process_audio(bucket, key)
            else:
                print(f"Ignoring unsupported file type: {key}")
        return {
            'statusCode': 200,
            'body': json.dumps('Processing complete')
        }
    except Exception as e:
        print(f"Error in lambda_handler: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps(f"Error: {str(e)}")
        }

def process_image(bucket, key):
    """下载图像 -> 用 YOLO 推理 -> 写 DynamoDB"""
    # 下载到 /tmp
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        local_path = tmp.name
    s3_client.download_file(bucket, key, local_path)
    print(f"Downloaded image {key} to {local_path}")

    # YOLO 推理，返回 {tag_name: count, ...}
    try:
        tag_counts = image_prediction(
            image_path=local_path,
            result_filename=None,      # 不保存可视化结果，仅返回字典
            save_dir=None,
            confidence=0.5,
            model=YOLO_MODEL_PATH
        )
        print(f"YOLO detected tags for {key}: {tag_counts}")
    except Exception as ex:
        print(f"YOLO inference failed for {key}: {ex}")
        tag_counts = {}

    put_to_dynamodb(bucket, key, "image", tag_counts, thumbnail_url="")  # 图像暂不写缩略图

def process_audio(bucket, key):
    """下载音频 -> BirdNET-Analyzer 推理 -> 写 DynamoDB"""
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        local_path = tmp.name
    s3_client.download_file(bucket, key, local_path)
    print(f"Downloaded audio {key} to {local_path}")

    tag_counts = {}
    try:
        # 打开音频（测试可读性）
        open_audio_file(local_path, sample_rate=48000, offset=0.0, duration=1.0)

        # 构造 Analyzer + Recording 进行 BirdNET 推理
        analyzer = Analyzer(
            classifier_model_path=None,       # 使用默认模型
            classifier_labels_path=None       # 使用内置标签
        )
        rec = Recording(
            analyzer,
            local_path,
            lat=None,
            lon=None,
            date=datetime.utcnow(),
            min_conf=BIRDNET_MIN_CONF
        )
        rec.analyze()
        for det in rec.detections:
            name = det["common_name"]
            tag_counts[name] = tag_counts.get(name, 0) + 1
        print(f"BirdNET detected tags for {key}: {tag_counts}")
    except Exception as ex:
        print(f"BirdNET-Analyzer failed for {key}: {ex}")
        tag_counts = {}

    put_to_dynamodb(bucket, key, "audio", tag_counts, thumbnail_url="")  # 音频无缩略图

def put_to_dynamodb(bucket, key, file_type, detected_map, thumbnail_url=""):
    """
    将推理结果写入 DynamoDB，条目结构：
    PK = "FILE#s3://bucket/key"
    SK = "METADATA"
    FileType = 文件类型 ("image"或"audio")
    OriginalUrl = "https://bucket.s3.amazonaws.com/key"
    ThumbnailUrl = 缩略图 URL（如图像无，请传空字符串）
    DetectedTags = Map<标签名, Number>
    UploadTimestamp = 当时 UTC 时间
    同时为每个 detected_map 中的标签创建一条 GSI 项：
      PK = "TAG#<标签名>"
      SK = "FILE#s3://bucket/key"
      BirdCountInFile = 对应数量
    """
    file_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{file_url}"
    timestamp = datetime.utcnow().isoformat()

    # 构造 DetectedTags 的 DynamoDB 格式
    tags_map = { name: {"N": str(count)} for name, count in detected_map.items() }

    item = {
        "PK": {"S": pk},
        "SK": {"S": "METADATA"},
        "FileType": {"S": file_type},
        "OriginalUrl": {"S": f"https://{bucket}.s3.amazonaws.com/{key}"},
        "ThumbnailUrl": {"S": thumbnail_url or ""},
        "DetectedTags": {"M": tags_map},
        "UploadTimestamp": {"S": timestamp}
    }

    try:
        dynamodb_client.put_item(TableName=DDB_TABLE, Item=item)
        print(f"DynamoDB main item written: {pk}")
    except Exception as e:
        print(f"Failed to write main item for {pk}: {e}")

    # 写入 GSI 项
    for name, count in detected_map.items():
        gsi_item = {
            "PK": {"S": f"TAG#{name}"},
            "SK": {"S": pk},
            "BirdCountInFile": {"N": str(count)}
        }
        try:
            dynamodb_client.put_item(TableName=DDB_TABLE, Item=gsi_item)
            print(f"GSI item written: TAG#{name} -> {pk}")
        except Exception as e:
            print(f"Failed to write GSI item for {name}: {e}")
