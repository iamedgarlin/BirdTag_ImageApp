import os
import json
import boto3
import uuid

s3 = boto3.client("s3")
UPLOAD_BUCKET = os.environ["UPLOAD_BUCKET"] 

ALLOWED_CONTENT_TYPES = ['image/jpeg', 'image/png', 'image/jpg']

def lambda_handler(event, context):
    try:
        body = json.loads(event.get("body", "{}"))
        content_type = body.get("contentType")

        if not content_type:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing 'contentType' in request body"})
            }

        if content_type not in ALLOWED_CONTENT_TYPES:
            return {
                "statusCode": 400,
                "body": json.dumps({
                    "error": f"Invalid contentType. Allowed types are: {', '.join(ALLOWED_CONTENT_TYPES)}"
                })
            }

        file_extension = content_type.split('/')[-1]
        object_key = f"temp/{uuid.uuid4()}.{file_extension}"

        presigned_url = s3.generate_presigned_url(
            'put_object',
            Params={
                'Bucket': UPLOAD_BUCKET,
                'Key': object_key,
                'ContentType': content_type
            },
            ExpiresIn=300  # URL expires in 5 minutes
        )

        return {
            "statusCode": 200,
            "headers": {
                "Access-Control-Allow-Origin": "*",
                "Access-Control-Allow-Headers": "Content-Type,Authorization",
                "Access-Control-Allow-Methods": "OPTIONS,GET,PUT,POST"
            },
            "body": json.dumps({
                "uploadUrl": presigned_url,
                "key": object_key 
            })
        }
    except Exception as e:
        print("Error:", e)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": "Could not generate upload URL."})
        }