import json
import boto3

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')

def lambda_handler(event, context):
    print("Event:", event)

    params = event.get('queryStringParameters', {})
    bird_name = params.get('bird', '')

    if not bird_name:
        return {
            'statusCode': 400,
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type,Authorization',
                'Access-Control-Allow-Methods': 'GET,OPTIONS'
            },
            'body': json.dumps({'error': 'Missing bird name'})
        }

    # DynamoDB query
    partition_key = f'TAG#{bird_name}'
    response = table.query(
        KeyConditionExpression=boto3.dynamodb.conditions.Key('PK').eq(partition_key)
    )

    items = response.get('Items', [])
    matching_items = []

    for item in items:
        result = {
            'full_url': item.get('SK', ''),
            'file_type': 'image'  
        }
        matching_items.append(result)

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
