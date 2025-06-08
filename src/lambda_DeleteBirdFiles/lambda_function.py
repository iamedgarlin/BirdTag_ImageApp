import boto3
import os
import json

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ['DYNAMODB_TABLE'])

def lambda_handler(event, context):
    try:
        # API Gateway (proxy integration) 需要解析 body
        if isinstance(event.get("body"), str):
            body = json.loads(event["body"])
        else:
            body = event.get("body", {})

        urls = body.get("urls", [])
        if not urls:
            return build_response(400, "No 'urls' provided.")

        for s3_uri in urls:
            # 1. Delete file from S3
            bucket, key = parse_s3_uri(s3_uri)
            s3.delete_object(Bucket=bucket, Key=key)

            # 2. Delete main metadata item
            pk = f"FILE#{s3_uri}"
            table.delete_item(Key={"PK": pk, "SK": "METADATA"})

            # 3. Try to fetch the metadata to check for tags/thumbnail
            metadata = table.get_item(Key={"PK": pk, "SK": "METADATA"}).get("Item", {})
            tags = metadata.get("DetectedTags", {})

            # 4. Delete all GSI entries for detected tags
            for tag in tags:
                tag_pk = f"TAG#{tag}"
                table.delete_item(Key={"PK": tag_pk, "SK": pk})

            # 5. Delete thumbnail if present
            thumbnail_uri = metadata.get("S3ThumbnailUrl")
            if thumbnail_uri:
                thumb_bucket, thumb_key = parse_s3_uri(thumbnail_uri)
                s3.delete_object(Bucket=thumb_bucket, Key=thumb_key)

        return build_response(200, f"{len(urls)} files and records deleted.")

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
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "POST, OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type,Authorization"
        },
        "body": json.dumps({
            "message": body_text
        })
    }