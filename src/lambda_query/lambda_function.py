import json
import boto3

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')  # DynamoDB Table Name.

def lambda_handler(event, context):
    print("Event:", event)

    #  Parse the input parameters
    if event.get('httpMethod') == 'GET':
        params = event.get('queryStringParameters', {})
        query_tags = {k: int(v) for k, v in params.items()}
    else:
        body = json.loads(event.get('body', '{}'))
        query_tags = {k: int(v) for k, v in body.items()}
    
    print("Query Tags:", query_tags)

    # Scan DynamoDB
    response = table.scan()
    items = response['Items']

    # Logical AND filtering
    matching_items = []
    for item in items:
        tags = item.get('tags', {})
        if all(tags.get(tag, 0) >= count for tag, count in query_tags.items()):
            result = {
                'thumbnail_url': item.get('thumbnail_url'),
                'full_url': item.get('full_url'),
                'file_type': item.get('file_type')
            }
            matching_items.append(result)
    
    # Return the JSON response
    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps({'results': matching_items})
    }
