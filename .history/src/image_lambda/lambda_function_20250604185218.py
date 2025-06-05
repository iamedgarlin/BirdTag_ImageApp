import os
import json
import tempfile
import boto3
from urllib.parse import unquote_plus
from datetime import datetime

from birds_detection import image_prediction

# AWS 客户端
s3_client = boto3.client('s3')
dynamodb = boto3.client('dynamodb')

# 环境变量
TABLE_NAME      = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaFiles')
MIN_CONFIDENCE  = float(os.environ.get('MIN_CONFIDENCE', '0.25'))
MODEL_S3_BUCKET = os.environ.get('MODEL_S3_BUCKET', 'birdtag-uploads-group1')
MODEL_S3_KEY    = os.environ.get('MODEL_S3_KEY', 'models/model.pt')

def lambda_handler(event, context):
    """
    1. 下载模型到 /tmp（如果尚未下载）
    2. 对上传到 S3 的每一条记录做 YOLO 推理
    3. 将结果写入 DynamoDB（主记录 + GSI 记录）
    """
    print("Event received:", json.dumps(event))
    try:
        # —— 1. 把 model.pt 从 S3 下载到 /tmp/model.pt —— 
        local_model_path = '/tmp/model.pt'
        if not os.path.exists(local_model_path):
            try:
                os.makedirs('/tmp', exist_ok=True)
                print("Downloading model from s3://%s/%s to %s" % (MODEL_S3_BUCKET, MODEL_S3_KEY, local_model_path))
                s3_client.download_file(MODEL_S3_BUCKET, MODEL_S3_KEY, local_model_path)
                print("Model downloaded")
            except Exception as ex:
                print("Error downloading model:", ex)
                # 如果下载失败，就无法继续后续推理，直接返回
                return {"statusCode": 500, "body": json.dumps("Model download failed: %s" % ex)}

        # —— 2. 逐条解析 S3 触发记录，做图像推理 —— 
        for record in event.get('Records', []):
            bucket = record['s3']['bucket']['name']
            key    = unquote_plus(record['s3']['object']['key'])
            print(f"Processing s3://{bucket}/{key}")

            # 只处理 .jpg/.jpeg/.png
            ext = key.lower().split('.')[-1]
            if ext not in ['jpg', 'jpeg', 'png']:
                print("Not an image, skipping:", key)
                continue

            # 2.1 在 /tmp 下创建一个临时文件，下载 S3 上的图片
            suffix = os.path.splitext(key)[1]
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmpf:
                local_img_path = tmpf.name
            try:
                s3_client.download_file(bucket, key, local_img_path)
                print("Image downloaded to", local_img_path)
            except Exception as ex:
                print("Error downloading image:", ex)
                continue

            # 2.2 调用 image_prediction 做推理
            result_filename = os.path.basename(key).replace('.', '_annotated.')
            detected_map = image_prediction(local_img_path,
                                            result_filename=result_filename,
                                            save_dir="/tmp/image_results",
                                            confidence=MIN_CONFIDENCE,
                                            model_path=local_model_path)
            print(f"Inference result for {key}: {detected_map}")

            # 2.3 写入 DynamoDB：主记录 + GSI
            put_to_dynamodb(bucket, key, "image", detected_map)

            # （可选）如果你想把带框图也上传回 S3，可以在这里加一段上传 /tmp/image_results/<result_filename> 的逻辑

        return {"statusCode": 200, "body": json.dumps("Done")}
    except Exception as e:
        print("Unhandled error in lambda_handler:", e)
        return {"statusCode": 500, "body": json.dumps(str(e))}


def put_to_dynamodb(bucket, key, file_type, detected_map):
    """
    目标 DynamoDB 表里的两种 Item：
    1) 主记录：PK="FILE#s3://bucket/key", SK="METADATA"
    2) 对于每个 detected_map 中的标签，写一条 GSI 项：PK="TAG#<name>", SK="FILE#s3://bucket/key"
    """
    file_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{file_url}"
    sk = "METADATA"
    timestamp = datetime.utcnow().isoformat()

    # 构造 DetectedTags（DynamoDB Map 类型）
    tags_map = {}
    for name, count in detected_map.items():
        tags_map[name] = {"N": str(count)}

    # 1) 主记录
    item = {
        "PK":             {"S": pk},
        "SK":             {"S": sk},
        "FileType":       {"S": file_type},
        "OriginalUrl":    {"S": f"https://{bucket}.s3.amazonaws.com/{key}"},
        "ThumbnailUrl":   {"S": ""},         # Image Lambda 不生成缩略图，留空
        "DetectedTags":   {"M": tags_map},
        "UploadTimestamp":{"S": timestamp}
    }
    try:
        dynamodb.put_item(TableName=TABLE_NAME, Item=item)
        print("Main record written:", pk)
    except Exception as ex:
        print("Error writing main record:", ex)

    # 2) GSI 项：如果没有标签，则跳过
    for name, count in detected_map.items():
        gsi_item = {
            "PK":              {"S": f"TAG#{name}"},
            "SK":              {"S": pk},
            "BirdCountInFile": {"N": str(count)}
        }
        try:
            dynamodb.put_item(TableName=TABLE_NAME, Item=gsi_item)
            print(f"GSI record written: TAG#{name} -> {pk}")
        except Exception as ex:
            print("Error writing GSI record:", ex)
