import json
import boto3
from botocore.exceptions import ClientError
import decimal

# Initialize DynamoDB client outside the handler for better performance
dynamodb = boto3.resource('dynamodb')
table_name = 'BirdTagMediaFiles'
table = dynamodb.Table(table_name)

# --- 2. Add helper function to convert Decimal types ---
def convert_decimals_to_native_types(obj):
    if isinstance(obj, list):
        return [convert_decimals_to_native_types(i) for i in obj]
    elif isinstance(obj, dict):
        return {k: convert_decimals_to_native_types(v) for k, v in obj.items()}
    elif isinstance(obj, decimal.Decimal):
        if obj % 1 == 0: # If it's a whole number, convert to int
            return int(obj)
        else: # Otherwise, convert to float
            return float(obj)
    return obj
# --- End of helper function ---

def lambda_handler(event, context):
    try:
        print("Received event:", event)

        # 1. Parse the request body from API Gateway
        if 'body' not in event or not event['body']:
            return {'statusCode': 400, 'body': json.dumps({'error': 'Missing request body'})}
        try:
            payload = json.loads(event['body'])
        except json.JSONDecodeError:
            return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid JSON format'})}

        # 2. Validate if basic input fields exist
        required_fields = ['url', 'operation', 'tags']
        for field in required_fields:
            if field not in payload:
                return {'statusCode': 400, 'body': json.dumps({'error': f'Missing field: {field}'})}
        
        s3_urls = payload['url']
        operation = payload['operation'] # 0 for remove, 1 for add
        tags_to_modify_str = payload['tags']

        # 3. Validate input field types and values (condensed)
        if not (isinstance(s3_urls, list) and s3_urls and all(isinstance(url, str) for url in s3_urls)):
            return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid "url" field'})}
        if operation not in [0, 1]:
            return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid "operation" field'})}
        if not (isinstance(tags_to_modify_str, list) and all(isinstance(tag_str, str) for tag_str in tags_to_modify_str)):
             return {'statusCode': 400, 'body': json.dumps({'error': 'Invalid "tags" field format'})}

        # 4. Parse the "tags" list (condensed)
        parsed_tags = []
        if tags_to_modify_str:
            for tag_str in tags_to_modify_str:
                parts = tag_str.split(',')
                if len(parts) != 2: return {'statusCode': 400, 'body': json.dumps({'error': f'Invalid tag: {tag_str}'})}
                species, count_str = parts[0].strip(), parts[1].strip()
                if not species: return {'statusCode': 400, 'body': json.dumps({'error': f'Empty species in tag: {tag_str}'})}
                try:
                    count = int(count_str)
                    if count <= 0: return {'statusCode': 400, 'body': json.dumps({'error': f'Count <=0 for {species}'})}
                except ValueError: return {'statusCode': 400, 'body': json.dumps({'error': f'Non-int count for {species}'})}
                parsed_tags.append({'species': species, 'count': count})
        
        if not parsed_tags and tags_to_modify_str:
            return {'statusCode': 400, 'body': json.dumps({'error': 'No valid tags after parsing'})}

        print("Parsed S3 URLs:", s3_urls)
        print("Operation:", "add" if operation == 1 else "remove")
        print("Parsed tags to modify:", parsed_tags)
        
        results_details = [] 
        processed_all_successfully = True

        for s3_url in s3_urls:
            current_s3_url_status = {"url": s3_url}
            try:
                response = table.get_item(Key={'s3_url': s3_url})
                item = response.get('Item')

                if not item:
                    print(f"Item not found for S3 URL: {s3_url}")
                    current_s3_url_status['status'] = 'not_found'
                    current_s3_url_status['message'] = 'File record not found in database.'
                    processed_all_successfully = False 
                    results_details.append(current_s3_url_status)
                    continue

                current_detected_birds = item.get('detected_birds', {}) 
                print(f"Existing tags for {s3_url}: {current_detected_birds}") # This might print Decimals

                if operation == 1: # Add operation
                    for tag_to_add in parsed_tags:
                        species = tag_to_add['species']
                        count_to_add = tag_to_add['count']
                        current_value = current_detected_birds.get(species, 0)
                        if not isinstance(current_value, decimal.Decimal):
                            current_value = decimal.Decimal(current_value)
                        current_detected_birds[species] = current_value + decimal.Decimal(count_to_add)
                elif operation == 0: # Remove operation
                    for tag_to_remove in parsed_tags:
                        species = tag_to_remove['species']
                        count_to_remove = tag_to_remove['count']
                        if species in current_detected_birds:
                            current_value = current_detected_birds.get(species, decimal.Decimal(0))
                            if not isinstance(current_value, decimal.Decimal):
                                current_value = decimal.Decimal(current_value)
                            
                            updated_count = current_value - decimal.Decimal(count_to_remove)
                            if updated_count <= 0:
                                del current_detected_birds[species]
                            else:
                                current_detected_birds[species] = updated_count
                
                print(f"Updated tags for {s3_url} (before DB write): {current_detected_birds}")

                table.update_item(
                    Key={'s3_url': s3_url},
                    UpdateExpression="SET detected_birds = :new_tags",
                    ExpressionAttributeValues={':new_tags': current_detected_birds}, # boto3 handles Decimal here
                    ReturnValues="UPDATED_NEW"
                )
                current_s3_url_status['status'] = 'updated'
                current_s3_url_status['new_tags'] = current_detected_birds # This will contain Decimals if operations resulted in them
                results_details.append(current_s3_url_status)

            except ClientError as e:
                print(f"Error processing S3 URL {s3_url}: {e.response['Error']['Message']}")
                current_s3_url_status['status'] = 'error'; current_s3_url_status['message'] = e.response['Error']['Message']
                processed_all_successfully = False; results_details.append(current_s3_url_status)
            except Exception as e_gen:
                print(f"Generic error processing S3 URL {s3_url}: {str(e_gen)}")
                current_s3_url_status['status'] = 'error'; current_s3_url_status['message'] = str(e_gen)
                processed_all_successfully = False; results_details.append(current_s3_url_status)
        
        final_status_code = 200 if processed_all_successfully else 207
        response_message = "All URLs processed successfully."
        if not processed_all_successfully:
            if any(d.get('status') == 'updated' for d in results_details):
                response_message = "Partial success. Some URLs could not be processed."
            else:
                response_message = "Failed to process any URLs."
                final_status_code = 400

        # --- 3. Before returning, convert Decimal types in results_details ---
        cleaned_results_details = convert_decimals_to_native_types(results_details)

        return {
            'statusCode': final_status_code,
            'body': json.dumps({
                'message': response_message,
                'details': cleaned_results_details # Use the cleaned data
            })
        }

    except Exception as e:
        # This will now print the "Decimal is not JSON serializable" if conversion helper itself failed or was missed
        print("Overall Lambda Error:", str(e)) 
        return {
            'statusCode': 500,
            'body': json.dumps({'error': 'An internal server error occurred.'})
        }