import os
import json
import tempfile
import boto3
from urllib.parse import unquote_plus
from datetime import datetime

# 图像推理相关
from ultralytics import YOLO
import supervision as sv
import cv2 as cv

# AWS 客户端
s3_client = boto3.client('s3')
dynamodb = boto3.client('dynamodb')

# 从环境变量读取
TABLE_NAME     = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaFiles')
MIN_CONFIDENCE = float(os.environ.get('MIN_CONFIDENCE', '0.5'))
YOLO_MODEL_PATH= os.environ.get('YOLO_MODEL_PATH', '/var/task/model.pt')

def lambda_handler(event, context):
    """
    由 S3 ObjectCreated 触发，只处理 image 后缀 (.jpg/.jpeg/.png)。
    """
    print("Event received:", json.dumps(event))
    for rec in event.get("Records", []):
        bucket = rec['s3']['bucket']['name']
        key    = unquote_plus(rec['s3']['object']['key'])
        ext    = key.lower().split('.')[-1]

        # 仅处理图像
        if ext in ('jpg','jpeg','png'):
            print(f"→ 图像推理: s3://{bucket}/{key}")
            run_image_inference(bucket, key)
        else:
            print(f"→ 跳过非图像文件: {key}")
    return {
        'statusCode': 200,
        'body': json.dumps('Image Lambda 完成')
    }

def run_image_inference(bucket, key):
    """
    1. 从 S3 下载到 /tmp
    2. YOLO 推理 (confidence >= MIN_CONFIDENCE)
    3. 将标签和计数写入 DynamoDB：主记录 + GSI 记录
    """
    # 1. 下载到 /tmp
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmpf:
        local_path = tmpf.name
    s3_client.download_file(bucket, key, local_path)
    print("Downloaded image to", local_path)

    # 2. YOLO 加载并推理
    try:
        model  = YOLO(YOLO_MODEL_PATH)
        result = model(local_path)[0]
        class_dict = model.names
    except Exception as e:
        print("YOLO 加载或推理失败:", e)
        return

    # 3. 统计符合阈值的类别计数
    detected = {}
    try:
        cls_ids = result.boxes.cls.cpu().numpy().astype(int)
        confs   = result.boxes.conf.cpu().numpy()
        for cls_id, conf in zip(cls_ids, confs):
            if conf >= MIN_CONFIDENCE:
                name = class_dict[cls_id]
                detected[name] = detected.get(name, 0) + 1
        print("Image 推理结果:", detected)
    except Exception as e:
        print("解析 YOLO 结果失败:", e)
        detected = {}

    # 4. 写入 DynamoDB
    write_to_dynamodb(bucket, key, "image", detected)


def write_to_dynamodb(bucket, key, file_type, detected_map):
    """
    写 DynamoDB：
      - 主记录: PK="FILE#s3://bucket/key", SK="METADATA"
      - GSI 记录: PK="TAG#<鸟名>", SK="FILE#s3://bucket/key"
    """
    file_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{file_url}"
    sk = "METADATA"
    ts = datetime.utcnow().isoformat()

    # DetectedTags 需要 Map 格式
    tags_map = { name: {"N": str(count)} for name, count in detected_map.items() }

    item = {
        "PK":  {"S": pk},
        "SK":  {"S": sk},
        "FileType":       {"S": file_type},
        "OriginalUrl":    {"S": f"https://{bucket}.s3.amazonaws.com/{key}"},
        "ThumbnailUrl":   {"S": ""},         # 图像我们暂不存缩略图
        "DetectedTags":   {"M": tags_map},
        "UploadTimestamp":{"S": ts}
    }
    try:
        dynamodb.put_item(TableName=TABLE_NAME, Item=item)
        print("主记录写入:", file_url)
    except Exception as e:
        print("写入主记录 DynamoDB 失败:", e)

    # GSI 记录：如果 detected_map 为空，这部分会跳过
    for name, count in detected_map.items():
        gsi_item = {
            "PK":              {"S": f"TAG#{name}"},
            "SK":              {"S": pk},
            "BirdCountInFile": {"N": str(count)}
        }
        try:
            dynamodb.put_item(TableName=TABLE_NAME, Item=gsi_item)
            print("GSI 写入:", f"TAG#{name} -> {pk}")
        except Exception as e:
            print("写入 GSI 失败:", e)
