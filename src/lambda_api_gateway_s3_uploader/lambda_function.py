import boto3
import json
import uuid
import os
from urllib.parse import unquote

# Get the target S3 bucket name from environment variables
TARGET_BUCKET_NAME = os.environ.get('TARGET_BUCKET_NAME')
s3_client = boto3.client('s3')

# Supported file types definition
SUPPORTED_IMAGE_TYPES = {'.jpg', '.jpeg', '.png', '.gif'}
SUPPORTED_AUDIO_TYPES = {'.mp3', '.wav', '.ogg'}
SUPPORTED_VIDEO_TYPES = {'.mp4', '.webm', '.mov'}

def get_file_extension(filename):
    """Get file extension in lowercase"""
    if not filename or '.' not in filename:
        return None
    return filename.lower().rsplit('.', 1)[-1]

def determine_upload_path(filename):
    """Determine upload path based on file type"""
    if not filename:
        return "uploads/"
    
    ext = get_file_extension(filename)
    if not ext:
        return "uploads/"
    
    ext_with_dot = f".{ext}"
    
    if ext_with_dot in SUPPORTED_IMAGE_TYPES:
        return "uploads/images/"
    elif ext_with_dot in SUPPORTED_AUDIO_TYPES or ext_with_dot in SUPPORTED_VIDEO_TYPES:
        return "uploads/"
    else:
        return "uploads/"

def is_supported_file_type(filename):
    """Check if file type is supported"""
    if not filename:
        return False
    
    ext = get_file_extension(filename)
    if not ext:
        return False
    
    ext_with_dot = f".{ext}"
    return (ext_with_dot in SUPPORTED_IMAGE_TYPES or 
            ext_with_dot in SUPPORTED_AUDIO_TYPES or 
            ext_with_dot in SUPPORTED_VIDEO_TYPES)

def lambda_handler(event, context):
    try:
        print(f"Received event: {json.dumps(event, default=str)}")
        
        # Handle CORS preflight requests
        if event.get('httpMethod') == 'OPTIONS':
            return {
                'statusCode': 200,
                'headers': {
                    'Access-Control-Allow-Origin': '*',
                    'Access-Control-Allow-Headers': 'Content-Type',
                    'Access-Control-Allow-Methods': 'POST, OPTIONS'
                },
                'body': ''
            }
        
        if not TARGET_BUCKET_NAME:
            raise ValueError("Environment variable 'TARGET_BUCKET_NAME' is not set.")
        
        # Parse request body
        if event.get('body'):
            try:
                body = json.loads(event['body'])
            except json.JSONDecodeError:
                raise ValueError("Invalid JSON in request body")
        else:
            raise ValueError("No request body found")
        
        # Get filename from request
        original_filename = body.get('filename')
        if not original_filename:
            raise ValueError("Filename is required")
        
        # URL decode filename if needed
        original_filename = unquote(original_filename)
        
        # Check if file type is supported
        if not is_supported_file_type(original_filename):
            raise ValueError(f"Unsupported file type. Supported types: {', '.join(SUPPORTED_IMAGE_TYPES | SUPPORTED_AUDIO_TYPES | SUPPORTED_VIDEO_TYPES)}")
        
        # Generate unique filename to avoid conflicts
        name_parts = original_filename.rsplit('.', 1)
        if len(name_parts) == 2:
            unique_filename = f"{name_parts[0]}_{uuid.uuid4().hex[:8]}.{name_parts[1]}"
        else:
            unique_filename = f"{original_filename}_{uuid.uuid4().hex[:8]}"
        
        # Determine upload path
        upload_path = determine_upload_path(unique_filename)
        s3_key = f"{upload_path}{unique_filename}"
        
        print(f"Original filename: {original_filename}")
        print(f"Unique filename: {unique_filename}")
        print(f"Upload path: {upload_path}")
        print(f"S3 Key: {s3_key}")
        
        # Get content type for the file
        content_type_map = {
            '.jpg': 'image/jpeg',
            '.jpeg': 'image/jpeg',
            '.png': 'image/png',
            '.gif': 'image/gif',
            '.mp3': 'audio/mpeg',
            '.wav': 'audio/wav',
            '.ogg': 'audio/ogg',
            '.mp4': 'video/mp4',
            '.webm': 'video/webm',
            '.mov': 'video/quicktime'
        }
        
        ext = get_file_extension(unique_filename)
        content_type = content_type_map.get(f'.{ext}', 'application/octet-stream')
        
        # Generate presigned POST instead of presigned URL
        presigned_post = s3_client.generate_presigned_post(
            Bucket=TARGET_BUCKET_NAME,
            Key=s3_key,
            Fields={
                'Content-Type': content_type,
                'ACL': 'private'
            },
            Conditions=[
                {'Content-Type': content_type},
                {'ACL': 'private'},
                ['content-length-range', 1, 100 * 1024 * 1024]  # 1 byte to 100MB
            ],
            ExpiresIn=3600  # URL expires in 1 hour
        )
        
        print(f"Generated presigned POST for {s3_key}")
        
        return {
            'statusCode': 200,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type',
                'Access-Control-Allow-Methods': 'POST, OPTIONS'
            },
            'body': json.dumps({
                'presignedPost': presigned_post,
                'fileName': unique_filename,
                'originalFileName': original_filename,
                'uploadPath': upload_path,
                's3Key': s3_key,
                'contentType': content_type,
                'fileType': ext or 'unknown',
                'expiresIn': 3600
            })
        }
    
    except Exception as e:
        print(f"Error: {str(e)}")
        import traceback
        traceback.print_exc()
        
        return {
            'statusCode': 400,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type',
                'Access-Control-Allow-Methods': 'POST, OPTIONS'
            },
            'body': json.dumps({
                'error': str(e),
                'message': 'Failed to generate presigned POST'
            })
        }