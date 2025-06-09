import json
import boto3
import os
import smtplib
from email.mime.text import MIMEText
from boto3.dynamodb.conditions import Key

# DynamoDB table
dynamodb = boto3.resource('dynamodb')
table = dynamodb.Table(os.environ.get('TABLE_NAME', 'birdtag_subscriptions'))

# Gmail SMTP credentials from environment variables
GMAIL_USERNAME = os.environ.get("GMAIL_USERNAME")
GMAIL_PASSWORD = os.environ.get("GMAIL_PASSWORD")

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

def send_gmail(email, label):
    subject = "BirdTagging: Subscription Confirmed"
    body = f"""Dear BirdTagginger,

You have successfully subscribed to the bird tag: {label.capitalize()}.
You will be notified whenever a new media file with this tag is uploaded.

View more at: https://d28hws2jhhh1z.cloudfront.net/index.html

Best Regards,
BirdTagging Team
"""
    msg = MIMEText(body)
    msg['Subject'] = subject
    msg['From'] = GMAIL_USERNAME
    msg['To'] = email

    try:
        with smtplib.SMTP_SSL('smtp.gmail.com', 465) as server:
            server.login(GMAIL_USERNAME, GMAIL_PASSWORD)
            server.sendmail(GMAIL_USERNAME, [email], msg.as_string())
        return True
    except Exception as e:
        print(f"[ERROR] Failed to send Gmail to {email}: {e}")
        return False

def lambda_handler(event, context):
    method = event.get('httpMethod', '').upper()

    if method == 'OPTIONS':
        return respond(200, {"message": "CORS OK"})

    body = json.loads(event.get('body') or '{}')

    if method == 'GET':
        email = event.get('queryStringParameters', {}).get('email')
        if not email:
            return respond(400, {"error": "Missing email"})

        try:
            result = table.query(KeyConditionExpression=Key('email').eq(email))
            labels = [item['label'] for item in result.get('Items', [])]
            return respond(200, {"email": email, "labels": labels})
        except Exception as e:
            return respond(500, {"error": str(e)})

    email = body.get('email')
    label = body.get('label')

    if method == 'POST':
        if not email or not label:
            return respond(400, {"error": "Missing email or label"})

        try:
            table.put_item(Item={'email': email, 'label': label})

            if not send_gmail(email, label):
                return respond(500, {"error": "Failed to send confirmation email"})

            return respond(200, {"message": f"Subscribed to {label}. Confirmation email sent."})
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