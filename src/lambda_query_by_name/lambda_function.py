import json
import boto3

dynamodb = boto3.resource('dynamodb')
table    = dynamodb.Table('BirdMediaFiles')

def lambda_handler(event, context):
    bird = (event.get('queryStringParameters') or {}).get('bird','').strip()
    if not bird:
        return {
            'statusCode':400,
            'headers':{ 'Content-Type':'application/json','Access-Control-Allow-Origin':'*' },
            'body': json.dumps({'error':'Missing bird name'})
        }

    resp = table.scan()
    items = resp.get('Items', [])

    results = []
    for item in items:
        tags = item.get('DetectedTags', {})
        if int(tags.get(bird, 0)) >= 1:
            results.append({
                'thumbnail_url': item.get('S3ThumbnailUrl', 'None'),
                'full_url':      item.get('PK','None').replace('FILE#',''),
                'file_type':     item.get('FileType','unknown')
            })

    return {
        'statusCode':200,
        'headers': { 'Content-Type':'application/json',
        'Access-Control-Allow-Origin':'*',
        'Access-Control-Allow-Methods':'GET,POST,OPTIONS',
        'Access-Control-Allow-Headers':'Content-Type' },
        'body': json.dumps({'results': results})
    }