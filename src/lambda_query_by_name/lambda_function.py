import json
import boto3

# Initialize the DynamoDB resource
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')  

def lambda_handler(event, context):
    print("Event:", event)
    
    # Parse GET parameters
    params = event.get('queryStringParameters', {})
    bird_name = params.get('bird', '').lower()
    
    print(f"Querying for bird: {bird_name}")
    
    # Scan DynamoDB
    response = table.scan()
    items = response['Items']
    
    # Filter the records containing the label of this bird
    matching_items = []
    for item in items:
        tags = item.get('tags', {})
        if bird_name in tags:
            result = {
                'thumbnail_url': item.get('thumbnail_url'),
                'full_url': item.get('full_url'),
                'file_type': item.get('file_type')
            }
            matching_items.append(result)
    
    # Return Result
    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'application/json'},
        'body': json.dumps({'results': matching_items})
    }
