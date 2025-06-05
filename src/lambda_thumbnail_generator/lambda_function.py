import boto3
import os
from PIL import Image
from io import BytesIO

s3 = boto3.client('s3')

def lambda_handler(event, context):
    buffer = None # Initialize for the finally block
    try:
        print("Event received:", event) # Print the event for easier debugging
        
        # Corrected: Get bucket and key from the 'detail' field of the EventBridge event
        bucket = event['detail']['bucket']['name']
        key = event['detail']['object']['key']
        
        print(f"Processing s3://{bucket}/{key}")

        # Internal Lambda filtering logic (as a second line of defense after EventBridge rule filtering)
        if not key.lower().endswith(('.jpg', '.jpeg', '.png')):
            print(f"File {key} is not a recognized image type (as per Lambda check). Skipping.")
            return {"message": "Not an image type (Lambda check)."}
        
        if "thumbnails/" in key: # Avoid processing files in the thumbnails/ directory to prevent recursion
            print(f"File {key} is already in thumbnails directory. Skipping.")
            return {"message": "File in thumbnails directory."}
        
        # Download the image from S3
        response = s3.get_object(Bucket=bucket, Key=key)
        image_data = response['Body'] # Get Body directly, Pillow can handle the stream
        image = Image.open(image_data)
        
        print(f"Image {key} downloaded and opened.")

        # Generate thumbnail
        image.thumbnail((300, 300))
        
        # Save thumbnail to in-memory buffer
        buffer = BytesIO()
        original_format = image.format if image.format in ['JPEG', 'PNG'] else 'JPEG'
        image.save(buffer, format=original_format)
        buffer.seek(0)
        
        # Target path for the thumbnail
        thumb_key = f"thumbnails/{os.path.basename(key)}"
        
        content_type = 'image/jpeg' if original_format == 'JPEG' else 'image/png'
        
        # Upload thumbnail to S3
        s3.put_object(
            Bucket=bucket,
            Key=thumb_key,
            Body=buffer,
            ContentType=content_type
        )
        
        print(f"Thumbnail saved to s3://{bucket}/{thumb_key}")
        return {
            "statusCode": 200,
            "message": f"Thumbnail created: s3://{bucket}/{thumb_key}"
        }
        
    except Exception as e:
        # Try to include bucket and key in the error message (if they were assigned in the try block)
        bucket_name_for_error = event.get('detail', {}).get('bucket', {}).get('name', 'UNKNOWN_BUCKET')
        key_name_for_error = event.get('detail', {}).get('object', {}).get('key', 'UNKNOWN_KEY')
        print(f"Error processing image s3://{bucket_name_for_error}/{key_name_for_error}: {str(e)}")
        # import traceback # Uncomment for full stack trace
        # print(traceback.format_exc())
        return {
            "statusCode": 500,
            "message": f"Error: {str(e)}"
        }
    finally:
        if buffer: # Ensure buffer was defined
            buffer.close()