import json
import boto3
import os

# Get the DynamoDB table name from environment variables or use a fallback
TABLE_NAME = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaData')
dynamodb_client = boto3.client('dynamodb')

def lambda_handler(event, context):
    print(f"Received event: {json.dumps(event)}")  # Debugging log

    try:
        body = json.loads(event['body']) if isinstance(event.get('body'), str) else event.get('body', {})
        file_urls = body.get('url', [])
        operation = body.get('operation')
        raw_tags = body.get('tags', [])

        # Input validation
        if not isinstance(file_urls, list) or not isinstance(raw_tags, list) or operation not in [0, 1]:
            return _response(400, 'Invalid input. Expecting url (list), tags (list of "name,count"), and operation (0 or 1).')

        # Parse tags into a dictionary
        parsed_tags = {}
        for tag in raw_tags:
            try:
                name, count_str = tag.split(',')
                count = int(count_str.strip())
                if count > 0:
                    parsed_tags[name.strip()] = count
            except (ValueError, AttributeError):
                print(f"Warning: Skipping invalid tag format -> {tag}")

        if not parsed_tags and raw_tags:
            return _response(400, 'No valid tags found. Format should be like "pigeon, 2".')

        results = []

        for url in file_urls:
            pk = f"FILE#{url}"
            sk = "METADATA"

            # Step 1: Get current item
            try:
                result = dynamodb_client.get_item(
                    TableName=TABLE_NAME,
                    Key={'PK': {'S': pk}, 'SK': {'S': sk}}
                )
                item = result.get('Item')
                if not item:
                    results.append({'url': url, 'status': 'error', 'message': 'Metadata not found.'})
                    continue
            except Exception as e:
                print(f"Error fetching item for {url}: {e}")
                results.append({'url': url, 'status': 'error', 'message': 'Error accessing database.'})
                continue

            # Step 2: Extract and update DetectedTags
            current_tags = {
                k: int(v['N']) for k, v in item.get('DetectedTags', {}).get('M', {}).items()
            }
            original_tags = set(current_tags.keys())

            if operation == 1:  # Add
                for name, count in parsed_tags.items():
                    current_tags[name] = current_tags.get(name, 0) + count
            elif operation == 0:  # Remove
                for name, count in parsed_tags.items():
                    if name in current_tags:
                        current_tags[name] -= count
                        if current_tags[name] <= 0:
                            del current_tags[name]

            updated_tags = {
                k: {'N': str(v)} for k, v in current_tags.items()
            }

            # Step 3: Update main item
            try:
                dynamodb_client.update_item(
                    TableName=TABLE_NAME,
                    Key={'PK': {'S': pk}, 'SK': {'S': sk}},
                    UpdateExpression="SET DetectedTags = :tags",
                    ExpressionAttributeValues={':tags': {'M': updated_tags}}
                )
            except Exception as e:
                print(f"Failed to update DetectedTags for {url}: {e}")
                results.append({'url': url, 'status': 'error', 'message': 'Failed to update tags.'})
                continue

            # Step 4: Update GSI items
            updated_tag_names = set(current_tags.keys())

            tags_to_add = updated_tag_names - original_tags
            tags_to_remove = original_tags - updated_tag_names
            tags_to_update = original_tags & updated_tag_names

            for tag in tags_to_add:
                try:
                    dynamodb_client.put_item(
                        TableName=TABLE_NAME,
                        Item={
                            'PK': {'S': f"TAG#{tag}"},
                            'SK': {'S': pk},
                            'BirdCountInFile': {'N': str(current_tags[tag])}
                        }
                    )
                except Exception as e:
                    print(f"Failed to add GSI item for tag '{tag}' in file {url}: {e}")

            for tag in tags_to_remove:
                try:
                    dynamodb_client.delete_item(
                        TableName=TABLE_NAME,
                        Key={
                            'PK': {'S': f"TAG#{tag}"},
                            'SK': {'S': pk}
                        }
                    )
                except Exception as e:
                    print(f"Failed to remove GSI item for tag '{tag}' in file {url}: {e}")

            for tag in tags_to_update:
                if tag in parsed_tags:  # Only update if it was modified
                    try:
                        dynamodb_client.update_item(
                            TableName=TABLE_NAME,
                            Key={'PK': {'S': f"TAG#{tag}"}, 'SK': {'S': pk}},
                            UpdateExpression="SET BirdCountInFile = :count",
                            ExpressionAttributeValues={':count': {'N': str(current_tags[tag])}}
                        )
                    except Exception as e:
                        print(f"Failed to update GSI item for tag '{tag}' in file {url}: {e}")

            results.append({'url': url, 'status': 'success', 'tags': current_tags})

        return _response(200, {'result': results})

    except Exception as e:
        print(f"Unhandled exception: {e}")
        return _response(500, 'Internal server error.')

def _response(status_code, body):
    return {
        'statusCode': status_code,
        'body': json.dumps(body),
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        }
    }