import json
import boto3
import os
from boto3.dynamodb.conditions import Key
from decimal import Decimal

class DecimalEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, Decimal):
            if obj % 1 == 0:
                return int(obj)
            else:
                return float(obj)
        return super(DecimalEncoder, self).default(obj)

# Initialize the DynamoDB client
dynamodb = boto3.resource('dynamodb')

def lambda_handler(event, context):
    """
    Scans the DynamoDB table to retrieve all file metadata items.
    Filters for items where the Primary Key (PK) begins with 'FILE#'.
    """
    try:
        # Get the table name from an environment variable
        table_name = os.environ.get('DYNAMODB_TABLE_NAME')
        if not table_name:
            raise ValueError("Environment variable DYNAMODB_TABLE_NAME is not set.")
            
        table = dynamodb.Table(table_name)

        # Scan operation to fetch all file items
        response = table.scan(
            FilterExpression=Key('PK').begins_with('FILE#')
        )
        
        items = response.get('Items', [])

        return {
            'statusCode': 200,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type,X-Amz-Date,Authorization,X-Api-Key,X-Amz-Security-Token',
                'Access-Control-Allow-Methods': 'GET,OPTIONS'
            },
            'body': json.dumps(items, cls=DecimalEncoder)
        }

    except Exception as e:
        # Log the error for debugging
        print(f"Error: {str(e)}")
        return {
            'statusCode': 500,
            'headers': {
                'Access-Control-Allow-Origin': '*',
                'Access-Control-Allow-Headers': 'Content-Type',
                'Access-Control-Allow-Methods': 'GET,OPTIONS'
            },
            'body': json.dumps({'error': 'An internal error occurred.', 'details': str(e)})
        }