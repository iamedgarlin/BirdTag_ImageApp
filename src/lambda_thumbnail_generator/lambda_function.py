import boto3
import os
from PIL import Image
from io import BytesIO

s3 = boto3.client('s3')

def lambda_handler(event, context):
    try:
        print("Event received:", event)
        
        # Get bucket name and uploaded file key from S3 event
        bucket = event['Records'][0]['s3']['bucket']['name']
        key = event['Records'][0]['s3']['object']['key']
        
        # Skip if it's not an image file or already a thumbnail
        if not key.lower().endswith(('.jpg', '.jpeg', '.png')) or "thumbnails/" in key:
            print("Not an image or already a thumbnail. Skipping.")
            return {"message": "Not an image or already a thumbnail."}
        
        # Download the image from S3
        response = s3.get_object(Bucket=bucket, Key=key)
        image = Image.open(response['Body'])
        
        # Generate thumbnail (longest side not exceeding 300 pixels)
        image.thumbnail((300, 300))
        
        # Save thumbnail to buffer
        buffer = BytesIO()
        # Preserve original format if possible, otherwise use JPEG
        original_format = image.format if image.format in ['JPEG', 'PNG'] else 'JPEG'
        image.save(buffer, format=original_format)
        buffer.seek(0)
        
        # Target path: thumbnails/original_filename
        thumb_key = f"thumbnails/{os.path.basename(key)}"
        
        # Set appropriate content type based on format
        content_type = 'image/jpeg' if original_format == 'JPEG' else 'image/png'
        
        # Upload thumbnail to S3
        s3.put_object(
            Bucket=bucket,
            Key=thumb_key,
            Body=buffer,
            ContentType=content_type
        )
        
        print(f"Thumbnail saved to {thumb_key}")
        return {
            "statusCode": 200,
            "message": f"Thumbnail created: {thumb_key}"
        }
        
    except Exception as e:
        print(f"Error processing image: {str(e)}")
        return {
            "statusCode": 500,
            "message": f"Error: {str(e)}"
        }
    finally:
        # Close buffer if it exists
        if 'buffer' in locals():
            buffer.close()