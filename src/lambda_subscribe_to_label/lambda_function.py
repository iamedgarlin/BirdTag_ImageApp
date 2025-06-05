import json
import boto3
import base64
import os

dynamodb = boto3.resource('dynamodb')
table_name = os.environ.get("TABLE_NAME", "LabelSubscriptions")
table = dynamodb.Table(table_name)

def parse_jwt_email(token):
    try:
        # Decode JWT payload
        payload = token.split('.')[1]
        padded = payload + '=' * (-len(payload) % 4)  # base64 padding
        decoded = base64.urlsafe_b64decode(padded)
        claims = json.loads(decoded)
        return claims.get("email")
    except Exception as e:
        print("Failed to parse token:", e)
        return None

def lambda_handler(event, context):
    try:
        # Get token from Authorization header
        headers = event.get("headers", {})
        auth_header = headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return {
                "statusCode": 401,
                "body": json.dumps({"error": "Missing or invalid Authorization header"})
            }
        
        token = auth_header.replace("Bearer ", "")
        email = parse_jwt_email(token)
        if not email:
            return {
                "statusCode": 403,
                "body": json.dumps({"error": "Unable to extract email from token"})
            }

        # Get label from body
        body = event.get("body")
        if body is None:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing request body"})
            }
        data = json.loads(body)
        label = data.get("label")
        if not label:
            return {
                "statusCode": 400,
                "body": json.dumps({"error": "Missing label"})
            }

        # Save to DynamoDB
        table.put_item(Item={"email": email, "label": label})

        return {
            "statusCode": 200,
            "body": json.dumps({"message": f"Subscribed to '{label}' successfully."})
        }

    except Exception as e:
        print("Error:", e)
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }