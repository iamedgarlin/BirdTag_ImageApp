import json
import boto3

from boto3.dynamodb.conditions import Attr

dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table('BirdMediaFiles')

def lambda_handler(event, context):

    params    = event.get('queryStringParameters') or {}
    bird_name = params.get('bird', '').strip()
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

    resp = table.scan(
        FilterExpression=Attr(f"DetectedTags.{bird_name}").gte(1)
    )
    items = resp.get('Items', [])

    results = []
    for it in items:
        raw_pk = it.get('PK', '')
        full   = raw_pk.replace('FILE#','')

        results.append({
            'thumbnail_url': it.get('S3ThumbnailUrl', 'None'),
            'full_url'     : full,
            'file_type'    : it.get('FileType', 'unknown')
        })

    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
            'Access-Control-Allow-Headers': 'Content-Type,Authorization',
            'Access-Control-Allow-Methods': 'GET,OPTIONS'
        },
        'body': json.dumps({'results': results})
    }