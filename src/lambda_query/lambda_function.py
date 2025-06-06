import json
import boto3

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')

def lambda_handler(event, context):
    print("Event:", event)

    # Parse query parameters（GET）
    if event.get('httpMethod') == 'GET':
        params = event.get('queryStringParameters', {})
        bird_name = params.get('bird', '')
        required_count = int(params.get('count', 1))  # The default is 1.
    else:
        body = json.loads(event.get('body', '{}'))
        bird_name = body.get('bird', '')
        required_count = int(body.get('count', 1))  # The default is 1.

    print(f"Query Bird Name: {bird_name}, Required Count: {required_count}")

    # Scan DynamoDB
    response = table.scan()
    items = response['Items']

    matching_items = []
    for item in items:
        tags = item.get('DetectedTags', {})
        bird_count = int(tags.get(bird_name, 0))  #  get number
        if bird_count >= required_count:
            result = {
                'thumbnail_url': item.get('S3ThumbnailUrl', 'None'),
                'full_url': item.get('PK', 'None'),
                'file_type': item.get('FileType', 'unknown')
            }
            matching_items.append(result)

    # return result
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',    
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,OPTIONS'
        },
        'body': json.dumps({'results': matching_items})
    }
