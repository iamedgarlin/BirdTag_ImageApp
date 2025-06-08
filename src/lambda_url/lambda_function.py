import json
import boto3

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')

def lambda_handler(event, context):
    print("Event:", event)
    
    params = event.get('queryStringParameters', {})
    thumbnail_url = params.get('thumbnail_url', '')
    print(f"Querying for thumbnail_url: {thumbnail_url}")
    
    response = table.scan()
    items = response['Items']
    
    result = {}
    for item in items:
        if item.get('S3ThumbnailUrl') == thumbnail_url:
            result = {
                'pk_url': item.get('PK', 'Not Found'),
                'file_type': item.get('FileType', 'Not Found')
            }
            break
    
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,OPTIONS'
        },
        'body': json.dumps({'results': result})
    }
