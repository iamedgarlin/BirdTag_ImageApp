import json
import boto3
import os
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource('dynamodb')
sns = boto3.client('sns')

TABLE_NAME = os.environ.get('TABLE_NAME', 'birdtag_subscriptions')
SNS_TOPIC_ARN = os.environ.get('SNS_TOPIC_ARN')  # Optional

table = dynamodb.Table(TABLE_NAME)

def respond(status, body):
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
            "Access-Control-Allow-Methods": "GET,POST,DELETE,OPTIONS",
            "Access-Control-Allow-Headers": "Content-Type,Authorization"
        },
        "body": json.dumps(body)
    }

def lambda_handler(event, context):
    method = event.get('httpMethod', '').upper()

    if method == 'OPTIONS':
        return respond(200, {"message": "CORS OK"})

    headers = event.get('headers', {})
    body = json.loads(event.get('body') or '{}')

    # Support GET (via query params) and others (via JSON body)
    if method == 'GET':
        email = event.get('queryStringParameters', {}).get('email')
        label = None
    else:
        email = body.get('email')
        label = body.get('label')

    if method == 'POST':
        if not email or not label:
            return respond(400, {"error": "Missing email or label"})

        try:
            # Save to DB
            table.put_item(Item={'email': email, 'label': label})

            # Try to subscribe user email to the SNS topic
            try:
                sns.subscribe(
                    TopicArn=SNS_TOPIC_ARN,
                    Protocol='email',
                    Endpoint=email
                )
            except Exception as sub_err:
                print("[WARN] SNS subscribe failed:", str(sub_err))

            return respond(200, {"message": f"Subscribed to {label}. Check your email to confirm."})

        except Exception as e:
            return respond(500, {"error": str(e)})

    elif method == 'GET':
        if not email:
            return respond(400, {"error": "Missing email"})

        try:
            result = table.query(
                KeyConditionExpression=Key('email').eq(email)
            )
            labels = [item['label'] for item in result.get('Items', [])]
            return respond(200, {"email": email, "labels": labels})

        except Exception as e:
            return respond(500, {"error": str(e)})

    elif method == 'DELETE':
        if not email or not label:
            return respond(400, {"error": "Missing email or label"})

        try:
            table.delete_item(Key={'email': email, 'label': label})
            return respond(200, {"message": f"Unsubscribed from {label}"})

        except Exception as e:
            return respond(500, {"error": str(e)})

    return respond(405, {"error": "Method not allowed"})