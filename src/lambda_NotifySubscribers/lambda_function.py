import boto3
import os
import json
import smtplib
from collections import defaultdict
from boto3.dynamodb.conditions import Key
from email.mime.text import MIMEText

# AWS clients
dynamodb = boto3.resource('dynamodb')

# Gmail credentials from environment
GMAIL_USER = os.environ.get('GMAIL_USER')
GMAIL_APP_PASSWORD = os.environ.get('GMAIL_APP_PASSWORD')

# DynamoDB table
SUB_TABLE_NAME = os.environ.get('SUBSCRIPTION_TABLE')
sub_table = dynamodb.Table(SUB_TABLE_NAME)

def send_gmail_email(to_email, subject, body_text):
    msg = MIMEText(body_text)
    msg['Subject'] = subject
    msg['From'] = GMAIL_USER
    msg['To'] = to_email

    try:
        with smtplib.SMTP("smtp.gmail.com", 587) as server:
            server.starttls()
            server.login(GMAIL_USER, GMAIL_APP_PASSWORD)
            server.send_message(msg)
        print(f"[OK] Sent Gmail to {to_email}")
    except Exception as e:
        print(f"[ERROR] Failed to send Gmail to {to_email}: {e}")

def lambda_handler(event, context):
    for record in event.get("Records", []):
        if record.get("eventName") != "INSERT":
            continue

        new_image = record.get("dynamodb", {}).get("NewImage", {})
        file_type = new_image.get("FileType", {}).get("S", "")
        s3_uri = new_image.get("PK", {}).get("S", "").replace("FILE#", "")
        file_name = s3_uri.split("/")[-1]
        tags_map = new_image.get("DetectedTags", {}).get("M", {})

        # Normalize detected tags to lowercase
        detected_tags = {k.lower(): int(v["N"]) for k, v in tags_map.items()}

        # Collect subscribers by tag
        all_subscribers = defaultdict(set)
        for tag in detected_tags:
            response = sub_table.query(
                IndexName="label-index",
                KeyConditionExpression=Key('label').eq(tag)
            )
            for item in response.get("Items", []):
                all_subscribers[tag].add(item['email'])

        # Invert: email -> set of matching tags
        email_to_tags = defaultdict(set)
        for tag, emails in all_subscribers.items():
            for email in emails:
                email_to_tags[email].add(tag)

        # Send email per user
        for email, tags in email_to_tags.items():
            tag_lines = "\n".join([f"{tag.capitalize()}: {detected_tags[tag]}" for tag in tags])
            body_text = (
                f"Dear BirdTagginger,\n\n"
                f"A new file has been uploaded that matches your subscribed tag(s): {', '.join([t.capitalize() for t in tags])}\n\n"
                f"File name: {file_name}\n"
                f"File type: {file_type}\n"
                f"Tags detected:\n{tag_lines}\n\n"
                f"URL: https://monash-birdtag-uploads-group1.s3.us-east-1.amazonaws.com/uploads/{file_name}\n\n"
                f"View more at: https://d28hws2jhhh1z.cloudfront.net/index.html\n\n"
                f"Best Regards,\nBirdTagging Team"
            )

            send_gmail_email(email, "BirdTagging: Your subscribed bird tag has new updates!", body_text)

    return {
        "statusCode": 200,
        "body": "Emails sent."
    }