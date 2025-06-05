import os
import boto3
from bird_detection.birds_detection import image_prediction_core
from urllib.parse import unquote_plus

dynamodb = boto3.client('dynamodb')
s3 = boto3.client('s3')

DDB_TABLE = os.environ.get("DDB_TABLE", "BirdTagMediaFiles")

def lambda_handler(event, context):
    try:
        print("Received event:", event)
        
        bucket = event['detail']['bucket']['name']
        key = event['detail']['object']['key']
        
        if not key.lower().endswith(('.jpg', '.jpeg', '.png')) or "thumbnails/" in key:
            print("Skip non-image or thumbnail file.")
            return {"message": "Skipped non-image or thumbnail file"}

        download_path = f"/tmp/{os.path.basename(key)}"
        s3.download_file(bucket, key, download_path)

        # Run YOLO prediction
        detected_tags = image_prediction_core(download_path)
        print("Detected tags:", detected_tags)

        s3_url = f"s3://{bucket}/{key}"
        pk = f"FILE#{s3_url}"
        thumbnail_url = f"s3://{bucket}/thumbnails/{os.path.basename(key)}"

        item = {
            'PK': {'S': pk},
            'SK': {'S': 'METADATA'},
            'FileType': {'S': 'image'},
            'S3ThumbnailUrl': {'S': thumbnail_url},
            'DetectedTags': {'M': {bird: {'N': str(count)} for bird, count in detected_tags.items()}}
        }

        dynamodb.put_item(TableName=DDB_TABLE, Item=item)

        # GSI
        for bird, count in detected_tags.items():
            gsi_item = {
                'PK': {'S': f"TAG#{bird}"},
                'SK': {'S': pk},
                'BirdCountInFile': {'N': str(count)}
            }
            dynamodb.put_item(TableName=DDB_TABLE, Item=gsi_item)

        return {"statusCode": 200, "message": f"Detected and recorded: {detected_tags}"}
    
    except Exception as e:
        print("Error:", str(e))
        return {"statusCode": 500, "message": str(e)}
