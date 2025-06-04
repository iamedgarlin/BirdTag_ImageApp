import os
import json
import tempfile
import boto3
from urllib.parse import unquote_plus
from datetime import datetime

# YOLO Image Inference Module
from bird_detection.birds_detection import image_prediction

# BirdNET-Analyzer 
from birdnet_analyzer.audio import open_audio_file
from birdnet_analyzer.analyzer import Analyzer, Recording

# Initialize the AWS client
s3_client = boto3.client('s3')
dynamodb_client = boto3.client('dynamodb')

# Environment variables
DDB_TABLE = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaFiles')
BIRDNET_MIN_CONF = float(os.environ.get('MIN_CONFIDENCE', '0.25'))
YOLO_MODEL_PATH = os.environ.get('YOLO_MODEL_PATH', '/var/task/bird_detection/model.pt')

def lambda_handler(event, context):
    """
    Lambda entry: Process S3 ObjectCreated events
    - If the file suffix is ​​.jpg/.jpeg/.png, use image reasoning (YOLO)
    - If the file suffix is ​​.wav/.mp3/.flac/.ogg/.m4a/.aac, use audio reasoning (BirdNET-Analyzer)
    The final result is written to DynamoDB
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
    """Download image -> Inference with YOLO -> Write to DynamoDB"""
    # Download to /tmp
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        local_path = tmp.name
    s3_client.download_file(bucket, key, local_path)
    print(f"Downloaded image {key} to {local_path}")

    # YOLO inference, returns {tag_name: count, ...}
    try:
        tag_counts = image_prediction(
            image_path=local_path,
            result_filename=None,      # Do not save the visualization results, only return the dictionary
            save_dir=None,
            confidence=0.5,
            model=YOLO_MODEL_PATH
        )
        print(f"YOLO detected tags for {key}: {tag_counts}")
    except Exception as ex:
        print(f"YOLO inference failed for {key}: {ex}")
        tag_counts = {}

    put_to_dynamodb(bucket, key, "image", tag_counts, thumbnail_url="")  # The image thumbnail is not written yet

def process_audio(bucket, key):
    """Download audio -> BirdNET-Analyzer reasoning -> Write to DynamoDB"""
    suffix = os.path.splitext(key)[1]
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        local_path = tmp.name
    s3_client.download_file(bucket, key, local_path)
    print(f"Downloaded audio {key} to {local_path}")

    tag_counts = {}
    try:
        # Turn on audio (test readability)
        open_audio_file(local_path, sample_rate=48000, offset=0.0, duration=1.0)

        # Construct Analyzer + Recording for BirdNET reasoning
        analyzer = Analyzer(
            classifier_model_path=None,       # Using the default model
            classifier_labels_path=None       # Using built-in tags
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

    put_to_dynamodb(bucket, key, "audio", tag_counts, thumbnail_url="")  # No thumbnail for audio

def put_to_dynamodb(bucket, key, file_type, detected_map, thumbnail_url=""):
    """
    Write the inference results to DynamoDB, the entry structure is:
    PK = "FILE#s3://bucket/key"
    SK = "METADATA"
    FileType = file type ("image" or "audio")
    OriginalUrl = "https://bucket.s3.amazonaws.com/key"
    ThumbnailUrl = thumbnail URL (if there is no image, please pass an empty string)
    DetectedTags = Map<tag name, Number>
    UploadTimestamp = current UTC time
    At the same time, create a GSI item for each tag in detected_map:
        PK = "TAG#<tag name>"
        SK = "FILE#s3://bucket/key"
        BirdCountInFile = corresponding number
    """
    file_url = f"s3://{bucket}/{key}"
    pk = f"FILE#{file_url}"
    timestamp = datetime.utcnow().isoformat()

    # Constructing the DynamoDB format for DetectedTags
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

    # Writing GSI Items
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
