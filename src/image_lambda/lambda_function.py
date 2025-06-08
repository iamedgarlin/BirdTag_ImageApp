import json

def lambda_handler(event, context):
    """
    GET /get-full-url?thumbnail_url=<url>
    Take thumbnail_url from query parameter, replace "thumbnails/" in path with "uploads/",
    return {"full_url": "<new_url>"}.
    """
    # 1. Take parameters
    params = event.get("queryStringParameters") or {}
    thumb = params.get("thumbnail_url")
    if not thumb:
        return {
            "statusCode": 400,
            "headers": {"Content-Type": "application/json"},
            "body": json.dumps({"error": "Missing 'thumbnail_url' parameter"})
        }

    # 2. Generate full_url
    full_url = thumb
    if thumb.startswith("s3://"):
        # s3://bucket/thumbnails/filename.ext
        # => s3://bucket/uploads/filename.ext
        parts = thumb[len("s3://"):].split("/", 1)
        if len(parts) == 2:
            bucket, key = parts
            if key.startswith("thumbnails/"):
                key = key.replace("thumbnails/", "uploads/", 1)
                full_url = f"s3://{bucket}/{key}"
    elif thumb.startswith("https://"):
        # https://bucket.s3.../thumbnails/filename.ext
        # => https://bucket.s3.../uploads/filename.ext
        full_url = thumb.replace("/thumbnails/", "/uploads/", 1)
    else:
        # Other formats are also tried
        full_url = thumb.replace("thumbnails/", "uploads/", 1)

    # 3. Return results
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps({"full_url": full_url})
    }
