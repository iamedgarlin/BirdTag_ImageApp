# inference_handler.py

import os
import json
import boto3
import datetime
import torch

# ——— 配置区域 ———
# DynamoDB 表名：与队友约定好的表名保持一致
TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "BirdMediaData")
# AWS 区域（如果需要）
REGION_NAME = os.getenv("AWS_REGION", "us-east-1")

# 初始化 AWS 客户端
s3 = boto3.client("s3", region_name=REGION_NAME)
dynamodb = boto3.client("dynamodb", region_name=REGION_NAME)

# ——— 模型加载 ———
MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "model.pt")
try:
    # 这里使用 ultralytics YOLOv5/YOLOv8 的加载方式示例
    # 如果你用的是 ultralytics YOLOv8，改成：YOLO(MODEL_PATH)
    yolo_model = torch.hub.load('ultralytics/yolov5', 'custom', path=MODEL_PATH, force_reload=False)
except Exception as e:
    print("❌ 模型加载失败：", e)
    yolo_model = None

# ——— 辅助函数：图片推理 ———
def infer_image_tags(local_path: str, conf_threshold: float = 0.5) -> dict:
    """
    用 YOLO 对一张本地图片推理，返回 {标签: 次数} 字典。
    """
    tags_count = {}
    if yolo_model is None:
        return tags_count

    results = yolo_model(local_path)
    # results.xyxy[0] 里每行格式：[x1, y1, x2, y2, confidence, class_id]
    for *box, conf, cls in results.xyxy[0].cpu().numpy():
        if conf < conf_threshold:
            continue
        label = yolo_model.names[int(cls)]
        tags_count[label] = tags_count.get(label, 0) + 1
    return tags_count

# ——— 辅助函数：视频推理 ———
def infer_video_tags(local_path: str, conf_threshold: float = 0.5) -> dict:
    """
    用 YOLO 对视频前若干帧做推理，返回 {标签: 次数} 字典。
    """
    tags_count = {}
    if yolo_model is None:
        return tags_count

    import cv2
    cap = cv2.VideoCapture(local_path)
    frame_count = 0
    max_frames = 150  # 最多处理 150 帧，避免耗时过长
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

# ——— 辅助函数：音频推理（示例） ———
def infer_audio_tags(local_path: str) -> dict:
    """
    用 BirdNET-Analyzer 打开并做初步“示例性”推理，返回 {标签: 次数}。
    真正代码里应改成调用 birdnet_analyzer.analyze 子包做完整识别。
    """
    tags_count = {}
    try:
        from birdnet_analyzer.audio import open_audio_file
        # 先打开音频，只做 demo
        sig, rate = open_audio_file(local_path, sample_rate=48000, offset=0.0, duration=None)
        # 这里仅示例“插入一个假标签”，后面你再改成真实调用 analyze：
        tags_count = {"dummy_tag": 1}
    except Exception as e:
        print("⚠️ 音频推理失败：", e)
    return tags_count

# ——— 辅助函数：获取文件类型 ———
def guess_file_type(key: str) -> str:
    """
    根据 S3 key 后缀判断文件类型：image / video / audio / unknown
    """
    key_low = key.lower()
    if key_low.endswith((".jpg", ".jpeg", ".png", ".bmp", ".gif")):
        return "image"
    if key_low.endswith((".mp4", ".mov", ".avi", ".mkv")):
        return "video"
    if key_low.endswith((".wav", ".mp3", ".flac", ".ogg")):
        return "audio"
    return "unknown"

# ——— 主处理函数 ———
def lambda_handler(event, context):
    """
    S3 上传触发后，会触发该函数。
    1. 解析 S3 通知，获取 bucket/key
    2. 把文件下载到 /tmp
    3. 根据文件类型做推理 → 得到 tags_count: Dict[str, int]
    4. 写入 DynamoDB 主表和 GSI 索引表
    """

    # 1. 解析 S3 事件
    try:
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]
    except Exception as e:
        print("❌ 无法解析 S3 事件：", e)
        return {"statusCode": 400, "body": "Bad S3 event"}

    # 2. 只处理 uploads/ 目录下的对象
    if not key.startswith("uploads/"):
        print(f"⚠ 跳过非 uploads/ 下的对象：{key}")
        return {"statusCode": 200, "body": "Skip non-uploads key"}

    # 3. 下载文件到 /tmp
    filename = os.path.basename(key)
    tmp_path = f"/tmp/{filename}"
    try:
        s3.download_file(bucket, key, tmp_path)
    except Exception as e:
        print("❌ 下载文件失败：", e)
        return {"statusCode": 500, "body": "S3 download error"}

    # 4. 根据后缀判断文件类型并推理
    file_type = guess_file_type(key)
    if file_type == "image":
        tags_count = infer_image_tags(tmp_path, conf_threshold=0.5)
    elif file_type == "video":
        tags_count = infer_video_tags(tmp_path, conf_threshold=0.5)
    elif file_type == "audio":
        tags_count = infer_audio_tags(tmp_path)
    else:
        print(f"⚠️ 不支持的文件类型：{file_type} ({key})")
        tags_count = {}

    # 5. 准备写入 DynamoDB 的字段
    s3_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{s3_url}"
    sk = "METADATA"

    # 把 tags_count 从 {tag: int} 转成 {tag: str(count)}，方便写入 DynamoDB Number
    # 同时保证即使没有标签，也写“空 Map”
    if tags_count:
        dynamo_tags_map = { tag: {"N": str(count)} for tag, count in tags_count.items() }
    else:
        dynamo_tags_map = {}

    # 5.1. 主表 Item
    item = {
        "PK": {"S": pk},
        "SK": {"S": sk},
        "FileType": {"S": file_type},
        "DetectedTags": {"M": dynamo_tags_map},
        # 如果是图片，附带缩略图字段；如果没有缩略图，可删除这一行或不写
        "S3ThumbnailUrl": {"S": f"s3://{bucket}/thumbnails/{filename}"} if file_type == "image" else {"S": ""},
        # 推荐加上上传时间戳
        "UploadTimestamp": {"S": datetime.datetime.utcnow().isoformat() + "Z"}
        # 如果能拿到上传者UserId，就写 "UserId": {"S": "<ID>"}  
    }

    # 6. 写入主表（PutItem）
    try:
        dynamodb.put_item(TableName=TABLE_NAME, Item=item)
        print(f"✅ 主表写入成功 → {pk}")
    except Exception as e:
        print("❌ 写入主表失败：", e)

    # 7. 写入 GSI 索引项：对每个标签，PK=TAG#<tag>, SK=FILE#<url>, BirdCountInFile=<count>
    for tag, count in tags_count.items():
        gsi_item = {
            "PK": {"S": f"TAG#{tag}"},
            "SK": {"S": pk},
            "BirdCountInFile": {"N": str(count)}
        }
        try:
            dynamodb.put_item(TableName=TABLE_NAME, Item=gsi_item)
            print(f"✅ GSI 写入成功 → TAG#{tag} -> {pk}")
        except Exception as e:
            print(f"❌ GSI 写入失败 (tag={tag}, file={pk})：", e)

    return {
        "statusCode": 200,
        "body": json.dumps({"message": "Inference Done", "DetectedTags": tags_count})
    }
