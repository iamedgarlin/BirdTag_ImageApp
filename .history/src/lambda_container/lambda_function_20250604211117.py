import os
import json
import boto3
import traceback

from ultralytics import YOLO
import cv2
import numpy as np
from birdnet_analyzer.audio import analyze as birdnet_analyze

# 从环境变量读取 DynamoDB 表名和 SNS Topic ARN
TABLE_NAME    = os.getenv("DYNAMODB_TABLE_NAME", "BirdMediaFiles")
SNS_TOPIC_ARN = os.getenv("SNS_TOPIC_ARN", "")

dynamodb = boto3.client("dynamodb")
sns      = boto3.client("sns")
s3       = boto3.client("s3")

# 预加载 YOLO 模型（Cold Start 时只做一次）
YOLO_MODEL_PATH = "./model.pt"
try:
    yolo_model = YOLO(YOLO_MODEL_PATH)
except Exception as e:
    print(f"[Error] 无法载入 YOLO 模型 {YOLO_MODEL_PATH}：{e}")
    yolo_model = None


def detect_birds_in_image(bucket: str, key: str) -> list:
    """
    下载 S3 上的图片 (bucket/key)，用 YOLO 模型检测鸟类。
    返回一个 bird_name 列表，置信度 >= 0.5 的每个检测实例都记录一次，后续统计数量。
    """
    try:
        resp = s3.get_object(Bucket=bucket, Key=key)
        img_bytes = resp["Body"].read()
        arr = np.frombuffer(img_bytes, np.uint8)
        img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if img is None:
            print(f"[Warning] 无法读取图片 s3://{bucket}/{key}")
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
        print(f"[Error] detect_birds_in_image 出错：{e}\n{traceback.format_exc()}")
        return []


def detect_birds_in_audio(bucket: str, key: str) -> dict:
    """
    下载 S3 上的音频 (bucket/key)，用 BirdNET-Analyzer analyze() 识别鸟类。
    返回一个 {species_name: count} 的字典（count 已是 int 或 str 均可）。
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
    向 DynamoDB 写入两类记录：
    1. 主文件 Metadata Item：PK="FILE#<file_url>", SK="METADATA"；属性：FileType、DetectedTags(Map)、UploadTimestamp
    2. 对每个 detected_tag，写一个 GSI Item：PK="TAG#<species>", SK="FILE#<file_url>", BirdCountInFile=<count>
    """
    pk = f"FILE#{file_url}"
    sk_meta = "METADATA"

    # 构造 DetectedTags Map：{ species: {"N": "<count>"} }
    tag_map = {}
    for sp, cnt in detected_tags.items():
        cnt_int = int(cnt) if isinstance(cnt, (int, str)) else 0
        if cnt_int > 0:
            tag_map[sp] = {"N": str(cnt_int)}

    # UploadTimestamp 填当前 ISO 字符串
    now_iso = boto3.utils.parse_timestamp(boto3.utils.get_service_module("dynamodb").Timestamp()).isoformat()

    # 写入主 Metadata Item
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

    # 写入 GSI 索引项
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
            print(f"[Error] 写入 GSI Item(TAG#{sp}) 失败：{e}\n{traceback.format_exc()}")
            # GSI 写失败不抛错，继续处理其他 tags


def publish_sns_notification(file_url: str, detected_tags: dict):
    """
    识别完成后，通过 SNS 发送邮件通知用户。Message 格式可以包含 file_url 和 detected_tags 信息。
    """
    if not SNS_TOPIC_ARN:
        print("[Warning] SNS_TOPIC_ARN 未配置，跳过发送通知")
        return

    try:
        msg = {
            "fileUrl": file_url,
            "detectedTags": detected_tags
        }
        sns.publish(
            TopicArn=SNS_TOPIC_ARN,
            Message=json.dumps(msg),
            Subject=f"[BirdTag] 文件已打标：{file_url}"
        )
    except Exception as e:
        print(f"[Error] SNS 发布失败：{e}\n{traceback.format_exc()}")
        # 发布失败不抛错，避免影响主流程


def handler_s3_event(event):
    """
    处理 S3 ObjectCreated 触发。每条记录包含 bucket/name。
    前端上传到 S3 后自动触发。识别完成后写入 DynamoDB 并发 SNS 通知。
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
                # 统计数量
                tag_counts = {}
                for b in bird_list:
                    tag_counts[b] = tag_counts.get(b, 0) + 1
                # 写入 DynamoDB
                put_metadata_and_gsi(file_url, "image", tag_counts)
                # 发 SNS 通知
                publish_sns_notification(file_url, tag_counts)
                results.append({"url": file_url, "status": "success", "tags": tag_counts})

            elif ext in ["wav", "flac", "mp3"]:
                tag_counts = detect_birds_in_audio(bucket, key)
                put_metadata_and_gsi(file_url, "audio", tag_counts)
                publish_sns_notification(file_url, tag_counts)
                results.append({"url": file_url, "status": "success", "tags": tag_counts})

            else:
                # 视频或其他格式暂不支持打标
                results.append({
                    "url": file_url,
                    "status": "ignored",
                    "message": f"Unsupported extension: {ext}"
                })

        return {"statusCode": 200, "body": json.dumps({"result": results})}

    except Exception as e:
        print(f"[Error] handler_s3_event 异常：{e}\n{traceback.format_exc()}")
        # 依然返回 200，让 S3 认为事件已被处理
        return {"statusCode": 200, "body": json.dumps({"message": "Error processing some records"})}


def lambda_handler(event, context):
    """
    Lambda 入口，仅处理 S3 触发的场景（前端将文件上传到 S3 后触发）。
    """
    print(f"[Info] Received event: {json.dumps(event)}")
    # 只处理 S3 触发
    if event.get("Records") and "s3" in event["Records"][0]:
        return handler_s3_event(event)
    else:
        # 如果有其他触发方式（理论上不需要），简单忽略
        print("[Warning] 非 S3 触发事件，已忽略")
        return {"statusCode": 200, "body": json.dumps({"message": "Ignored non-S3 event"})}
