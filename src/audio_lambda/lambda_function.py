import os
import json
import boto3
from urllib.parse import unquote_plus
from birdnet_analyzer.audio import detect

s3 = boto3.client('s3')
dynamodb = boto3.client('dynamodb')

# Read DynamoDB 
DDB_TABLE = os.environ.get("DDB_TABLE", "BirdMediaFiles")

# Only process audio files with the prefix uploads/
PREFIX = "uploads/"

# Supported audio suffixes
AUDIO_EXTS = ('.wav', '.mp3', '.flac', '.ogg', '.aac')

def lambda_handler(event, context):
    print("Event received:", json.dumps(event))
    detail = event.get('detail', {})
    bucket = detail.get('bucket', {}).get('name')
    key    = detail.get('object', {}).get('key')

    # Prefix & Suffix Filter
    if not key or not key.startswith(PREFIX):
        return {"statusCode": 200, "message": "Irrelevant prefix, skip."}
    if not key.lower().endswith(AUDIO_EXTS):
        return {"statusCode": 200, "message": "Not an audio file, skip."}

    # Download to /tmp
    filename = os.path.basename(key)
    tmp_path = f"/tmp/{filename}"
    try:
        s3.download_file(bucket, key, tmp_path)
        print(f"Downloaded s3://{bucket}/{key} to {tmp_path}")
    except Exception as e:
        print("S3 download failed:", e)
        return {"statusCode": 500, "message": str(e)}

    # Calling BirdNET analysis
    try:
        # detect returns (['Crow','Pigeon',...], [...])
        tags, confidences = detect(tmp_path)
        # Count the number of times each tag appears
        counts = {}
        for t in tags:
            counts[t] = counts.get(t, 0) + 1
        print("Detected tags:", counts)
    except Exception as e:
        print("Audio detection failed:", e)
        counts = {}

    # Preparing to write to DynamoDB
    s3_url = f"s3://{bucket}/{key}"
    pk     = f"FILE#{s3_url}"

    # 1) Primary metadata items
    metadata_item = {
        "PK": {"S": pk},
        "SK": {"S": "METADATA"},
        "FileType": {"S": "audio"},
        "DetectedTags": {
            "M": { bird: {"N": str(cnt)} for bird, cnt in counts.items() }
        }
    }
    try:
        dynamodb.put_item(TableName=DDB_TABLE, Item=metadata_item)
        print("Wrote metadata:", metadata_item)
    except Exception as e:
        print("DynamoDB put_item metadata error:", e)

    # 2) Write each tag index entry to the GSI
    for bird, cnt in counts.items():
        gsi_item = {
            "PK": {"S": f"TAG#{bird}"},
            "SK": {"S": pk},
            "BirdCountInFile": {"N": str(cnt)}
        }
        try:
            dynamodb.put_item(TableName=DDB_TABLE, Item=gsi_item)
            print("Wrote GSI item:", gsi_item)
        except Exception as e:
            print("DynamoDB put_item GSI error:", e)

    return {
        "statusCode": 200,
        "message": f"Processed audio file {s3_url}",
        "tags": counts
    }
