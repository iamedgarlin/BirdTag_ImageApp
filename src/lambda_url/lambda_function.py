import json
from urllib.parse import urlparse

import boto3
from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')

def convert_to_s3_path(url: str) -> str:
    url = url.strip()
    if url.startswith("s3://"):
        return url

    parsed = urlparse(url)
    host = parsed.netloc
    bucket = host.split(".")[0]
    key = parsed.path.lstrip("/")
    return f"s3://{bucket}/{key}"

def lambda_handler(event, context):
    print("Event:", event)
    
    params = event.get("queryStringParameters") or {}
    thumb_url = params.get("thumbnail_url", "").strip()
    
    if not thumb_url:
        return {
            "statusCode": 400,
            "headers": {
                "Content-Type": "application/json",
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type,Authorization",
                "Access-Control-Allow-Methods": "GET,OPTIONS"
            },
            "body": json.dumps({"error": "Missing thumbnail_url"})
        }

    s3_thumb = convert_to_s3_path(thumb_url)
    print(f"Looking for thumbnail: {s3_thumb}")

    resp = table.scan(
        FilterExpression=Attr("S3ThumbnailUrl").eq(s3_thumb)
    )
    items = resp.get("Items", [])
    
    result = {}
    if items:
        it = items[0]
        raw_pk = it.get("PK", "")
        full_url = raw_pk.replace("FILE#", "")
        result = {
            "thumbnail_url": it.get("S3ThumbnailUrl", None),
            "full_url": full_url,
            "file_type": it.get("FileType", None)
        }
    else:
        result = {
            "thumbnail_url": None,
            "full_url": None,
            "file_type": None
        }

    return {
        "statusCode": 200,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Headers": "Content-Type,Authorization",
            "Access-Control-Allow-Methods": "GET,OPTIONS"
        },
        "body": json.dumps({"results": result})
    }