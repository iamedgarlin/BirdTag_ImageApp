import json
import boto3
import os

TABLE_NAME = os.environ.get('DYNAMODB_TABLE_NAME', 'BirdMediaFiles')
dynamodb_client = boto3.client('dynamodb')

def _response(status_code, body):
    return {
        'statusCode': status_code,
        'body': json.dumps(body),
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        }
    }

def lambda_handler(event, context):
    print(f"Received event: {json.dumps(event)}")

    try:
        body = json.loads(event['body']) if isinstance(event.get('body'), str) else event.get('body', {})
        print(f"Processing body: {json.dumps(body)}")

        file_urls = body.get('url', [])
        operation = body.get('operation')
        raw_tags = body.get('tags', [])

        if not isinstance(file_urls, list) or not isinstance(raw_tags, list) or operation not in [0, 1]:
            print(f"Validation Error: Invalid input types or operation value.")
            return _response(400, 'Invalid input. Expecting url (list), tags (list of "name,count"), and operation (0 or 1).')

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
            return _response(400, 'No valid tags found. Format should be like "pigeon,2".')
        
        print(f"Action: {'ADD' if operation == 1 else 'REMOVE'} | Parsed Tags: {json.dumps(parsed_tags)}")

        results = []
        for url in file_urls:
            pk = f"FILE#{url}"
            sk = "METADATA"
            print(f"--- Processing URL: {url} ---")

            try:
                result = dynamodb_client.get_item(TableName=TABLE_NAME, Key={'PK': {'S': pk}, 'SK': {'S': sk}})
                item = result.get('Item')
                if not item:
                    print(f"Item not found for PK: {pk}")
                    results.append({'url': url, 'status': 'error', 'message': 'Metadata not found.'})
                    continue
                
                print(f"Found item. Current tags: {item.get('DetectedTags')}")
                
                current_tags = {k: int(v['N']) for k, v in item.get('DetectedTags', {}).get('M', {}).items()}
                original_tags_set = set(current_tags.keys())

                if operation == 1:  # Add
                    for name, count in parsed_tags.items():
                        current_tags[name] = current_tags.get(name, 0) + count
                elif operation == 0:  # Remove
                    for name, count in parsed_tags.items():
                        if name in current_tags:
                            current_tags[name] -= count
                            if current_tags[name] <= 0:
                                del current_tags[name]

                updated_tags_for_db = {k: {'N': str(v)} for k, v in current_tags.items()}
                print(f"Updating item with new tags: {json.dumps(updated_tags_for_db)}")

                dynamodb_client.update_item(
                    TableName=TABLE_NAME,
                    Key={'PK': {'S': pk}, 'SK': {'S': sk}},
                    UpdateExpression="SET DetectedTags = :tags",
                    ExpressionAttributeValues={':tags': {'M': updated_tags_for_db}}
                )

                updated_tags_set = set(current_tags.keys())
                tags_to_add_gsi = updated_tags_set - original_tags_set
                tags_to_remove_gsi = original_tags_set - updated_tags_set
                tags_to_update_gsi = original_tags_set & updated_tags_set

                for tag in tags_to_add_gsi:
                    print(f"GSI: Adding tag '{tag}'")
                    dynamodb_client.put_item(TableName=TABLE_NAME, Item={'PK': {'S': f"TAG#{tag}"}, 'SK': {'S': pk}, 'BirdCountInFile': {'N': str(current_tags[tag])}})
                
                for tag in tags_to_remove_gsi:
                    print(f"GSI: Removing tag '{tag}'")
                    dynamodb_client.delete_item(TableName=TABLE_NAME, Key={'PK': {'S': f"TAG#{tag}"}, 'SK': {'S': pk}})

                for tag in tags_to_update_gsi:
                    print(f"GSI: Updating tag '{tag}'")
                    dynamodb_client.update_item(TableName=TABLE_NAME, Key={'PK': {'S': f"TAG#{tag}"}, 'SK': {'S': pk}}, UpdateExpression="SET BirdCountInFile = :count", ExpressionAttributeValues={':count': {'N': str(current_tags[tag])}})

                results.append({'url': url, 'status': 'success', 'tags': current_tags})
                print(f"--- Finished processing URL: {url} ---")

            except Exception as e:
                print(f"Error processing item for {url}: {e}")
                results.append({'url': url, 'status': 'error', 'message': f'Error processing this file: {e}'})
                continue
        
        return _response(200, {'result': results})

    except Exception as e:
        print(f"Unhandled exception: {e}")
        return _response(500, f'Internal server error: {e}')