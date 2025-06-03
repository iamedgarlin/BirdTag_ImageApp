# inference_handler.py

import os
import json
import boto3
import torch

# ——— 1. DynamoDB 表名 & 区域 ———
REGION_NAME = os.getenv("AWS_REGION", "us-east-1")
TABLE_NAME = os.getenv("DYNAMODB_TABLE_NAME", "BirdMediaFiles")  # 与你在 AWS 上的表同名

# ——— 2. 初始化 AWS 客户端 ———
s3 = boto3.client("s3", region_name=REGION_NAME)
dynamodb = boto3.client("dynamodb", region_name=REGION_NAME)

# ——— 3. 模型加载（全局只加载一次） ———
# 模型权重放在 models/model.pt
MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "model.pt")
# 如果文件很大，建议把它加载到 /tmp 下再删除本地；但这里简化直接从项目目录加载
try:
    yolo_model = torch.hub.load('ultralytics/yolov5', 'custom', path=MODEL_PATH, force_reload=False)
    # 或者： yolo_model = torch.load(MODEL_PATH) 视你用的 YOLO 版本
except Exception as e:
    print("模型加载失败：", e)
    yolo_model = None

# ——— 4. Helper: 对图片/视频做推理，返回标签计数的 dict ———
def infer_image_simplified(local_path, conf_threshold=0.5):
    """
    用 YOLO 对图片做推理，返回标签→出现次数。
    """
    if yolo_model is None:
        return {}

    results = yolo_model(local_path)
    # 结果里每个检测项有 'name' (class) 和 'confidence'
    tags_count = {}
    for *box, conf, cls in results.xyxy[0].cpu().numpy():
        if conf < conf_threshold:
            continue
        label = yolo_model.names[int(cls)]
        tags_count[label] = tags_count.get(label, 0) + 1
    return tags_count

def infer_video_simplified(local_path, conf_threshold=0.5):
    """
    用 YOLO 对视频逐帧推理，返回标签→出现次数（简单统计）。
    如果视频很长，会推理很慢，演示时可只做前几秒。
    """
    if yolo_model is None:
        return {}

    import cv2
    cap = cv2.VideoCapture(local_path)
    tags_count = {}
    frame_count = 0
    while cap.isOpened() and frame_count < 150:  # 最多取 150 帧做演示
        ret, frame = cap.read()
        if not ret:
            break
        frame_count += 1
        results = yolo_model(frame)  # 传入 numpy 数组
        for *box, conf, cls in results.xyxy[0].cpu().numpy():
            if conf < conf_threshold:
                continue
            label = yolo_model.names[int(cls)]
            tags_count[label] = tags_count.get(label, 0) + 1
    cap.release()
    return tags_count

# ——— 5. Helper: 用 birdnet_analyzer 对音频做推理 ———
def infer_audio_simplified(local_path):
    """
    只做“加载音频并调用 BirdNET-Analyzer 的示例主流程”，
    实际的物种识别可以对接 birdnet_analyzer.analyze 子包的主函数。
    这里只示范如何打开音频并返回一个空 dict。
    """
    try:
        from birdnet_analyzer.audio import open_audio_file
        # 先把音频读进来，BirdNET-Analyzer 真正的识别要调用 analyze 子包
        sig, rate = open_audio_file(local_path, sample_rate=48000, offset=0.0, duration=None)
        # 这里只演示“能调用到 open_audio_file 就算 OK”，返回空 dict
        return {"dummy_tag": 1}
    except Exception as e:
        print("音频推理失败：", e)
        return {}

# ——— 6. 主处理函数 ———
def lambda_handler(event, context):
    """
    该函数被 S3 上传触发。event 中包含 bucket name、object key。 
    根据文件后缀判断类型，调用对应推理逻辑，然后把结果写入 DynamoDB 主表+GSI。
    """

    # 6.1. 解析 S3 事件
    try:
        record = event["Records"][0]
        bucket = record["s3"]["bucket"]["name"]
        key = record["s3"]["object"]["key"]
    except Exception as e:
        print("无法解析 S3 事件：", e)
        return {"statusCode": 400, "body": "Bad S3 event"}

    # 6.2. 只处理 uploads/ 目录下的文件
    if not key.startswith("uploads/"):
        print(f"跳过非 uploads/ 下的对象：{key}")
        return {"statusCode": 200, "body": "Skip non-uploads key"}

    # 6.3. 下载文件到 /tmp
    local_filename = os.path.basename(key)
    local_path = f"/tmp/{local_filename}"
    try:
        s3.download_file(bucket, key, local_path)
    except Exception as e:
        print("下载文件失败：", e)
        return {"statusCode": 500, "body": "S3 download error"}

    # 6.4. 根据扩展名判断类型并推理
    ext = local_filename.lower().split(".")[-1]
    if ext in ["jpg", "jpeg", "png"]:
        tags_count = infer_image_simplified(local_path, conf_threshold=0.5)
    elif ext in ["mp4", "mov", "avi", "mkv"]:
        tags_count = infer_video_simplified(local_path, conf_threshold=0.5)
    elif ext in ["wav", "mp3", "flac"]:
        tags_count = infer_audio_simplified(local_path)
    else:
        print(f"不支持的文件类型：{ext}")
        tags_count = {}

    # 6.5. 准备写入 DynamoDB 的数据
    s3_url = f"https://{bucket}.s3.amazonaws.com/{key}"
    pk = f"FILE#{s3_url}"
    sk = "METADATA"
    detected_tags = {tag: str(count) for tag, count in tags_count.items()}

    # 6.6. 写入主表： PK=FILE#<url>, SK=METADATA, DetectedTags={M: {tag:{N:count}, ...}}
    item = {
        "PK": {"S": pk},
        "SK": {"S": sk},
        "DetectedTags": {"M": {tag: {"N": count} for tag, count in detected_tags.items()}},
        # 如果是图片，可额外写一个 ThumbnailURL：
        "ThumbnailURL": {"S": s3_url.replace("/uploads/", "/thumbnails/")}  
    }
    try:
        dynamodb.put_item(TableName=TABLE_NAME, Item=item)
    except Exception as e:
        print("写入主表失败：", e)
        # 继续尝试写 GSI，即使主表失败，至少日志里会有错误
    else:
        print(f"主表插入成功：{pk}")

    # 6.7. 为每个标签写入/更新 GSI（TagSearchIndex）
    #      GSI 设计： PK=TAG#<tag>, SK=FILE#<url>, BirdCountInFile=<count>
    for tag, count in detected_tags.items():
        tag_pk = f"TAG#{tag}"
        try:
            dynamodb.put_item(
                TableName=TABLE_NAME,
                Item={
                    "PK": {"S": tag_pk},
                    "SK": {"S": pk},
                    "BirdCountInFile": {"N": count}
                }
            )
            print(f"GSI 插入成功：{tag_pk} -> {pk}")
        except Exception as e:
            print(f"GSI 写入失败 for tag={tag}, file={pk}: ", e)

    return {"statusCode": 200, "body": json.dumps({"message": "Inference done", "tags": detected_tags})}
