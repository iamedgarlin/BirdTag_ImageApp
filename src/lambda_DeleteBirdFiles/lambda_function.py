import boto3
import os
import json

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ['DYNAMODB_TABLE'])

def lambda_handler(event, context):
    try:
        # Parse JSON body
        if isinstance(event.get("body"), str):
            body = json.loads(event["body"])
        else:
            body = event.get("body", {})

        urls = body.get("urls", [])
        if not urls:
            return build_response(400, "No 'urls' provided.")

        deleted_count = 0

        for s3_uri in urls:
            # Parse S3 URI
            bucket, key = parse_s3_uri(s3_uri)
            pk = f"FILE#{s3_uri}"

            # Get metadata first (tags and thumbnail)
            metadata_resp = table.get_item(Key={"PK": pk, "SK": "METADATA"})
            metadata = metadata_resp.get("Item", {}) if metadata_resp else {}
            tags = metadata.get("DetectedTags", {})
            thumbnail_uri = metadata.get("S3ThumbnailUrl")

            # 1. Delete file from S3
            try:
                s3.delete_object(Bucket=bucket, Key=key)
            except Exception as e:
                print(f"Warning: Failed to delete S3 file {s3_uri}: {e}")

            # 2. Delete metadata
            table.delete_item(Key={"PK": pk, "SK": "METADATA"})

            # 3. Delete tag-based GSI entries
            for tag in tags:
                tag_pk = f"TAG#{tag}"
                table.delete_item(Key={"PK": tag_pk, "SK": pk})

            # 4. Delete thumbnail if present
            if thumbnail_uri:
                try:
                    thumb_bucket, thumb_key = parse_s3_uri(thumbnail_uri)
                    s3.delete_object(Bucket=thumb_bucket, Key=thumb_key)
                except Exception as e:
                    print(f"Warning: Failed to delete thumbnail {thumbnail_uri}: {e}")

            deleted_count += 1

        return build_response(200, f"{deleted_count} files and records deleted.")

    except Exception as e:
        return build_response(500, f"Error: {str(e)}")

def parse_s3_uri(s3_uri):
    """Convert s3://bucket/key into (bucket, key)"""
    if not s3_uri.startswith("s3://"):
        raise ValueError("Invalid S3 URI: " + s3_uri)
    parts = s3_uri.replace("s3://", "").split("/", 1)
    return parts[0], parts[1]

def build_response(status_code, body_text):
    return {
        "statusCode": status_code,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type,Authorization"
        },
        "body": json.dumps({
            "message": body_text
        })
    }