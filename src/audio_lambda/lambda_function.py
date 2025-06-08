import os
import json
import csv
import boto3
from birdnet_analyzer.analyze.core import analyze

s3  = boto3.client('s3')
ddb = boto3.client('dynamodb')

DDB_TABLE = os.environ.get('DDB_TABLE', 'BirdMediaFiles')

def lambda_handler(event, context):
    detail = event.get('detail', {})
    bucket = detail.get('bucket',{}).get('name')
    key    = detail.get('object',{}).get('key')
    if not (bucket and key) or not key.lower().endswith(('.wav','.flac','.mp3','.ogg','.m4a','.wma','.aiff','.aif')):
        return {'statusCode':200,'msg':'Skip invalid files'}

    # Download to /tmp
    local_path = f"/tmp/{os.path.basename(key)}"
    s3.download_file(bucket, key, local_path)

    # Running BirdNET analysis
    out_dir = '/tmp/output'
    os.makedirs(out_dir, exist_ok=True)
    analyze(input=local_path, output=out_dir, rtype=['csv'], combine_results=False)

    # Statistics CSV
    counts = {}
    for fn in os.listdir(out_dir):
        if not fn.endswith('.BirdNET.results.csv'):
            continue
        with open(os.path.join(out_dir,fn), newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            ck = next((k for k in reader.fieldnames if 'common' in k.lower()), None)
            for row in reader:
                sp = row.get(ck,'').strip()
                if sp:
                    counts[sp] = counts.get(sp,0) + 1

    # Writing to DynamoDB
    s3_url = f"s3://{bucket}/{key}"
    pk     = f"FILE#{s3_url}"
    # Main article
    ddb.put_item(TableName=DDB_TABLE, Item={
        'PK': {'S': pk},
        'SK': {'S': 'METADATA'},
        'FileType': {'S': 'audio'},
        'DetectedTags': {'M': {b:{'N':str(c)} for b,c in counts.items()}}
    })
    # GSI
    for b,c in counts.items():
        ddb.put_item(TableName=DDB_TABLE, Item={
            'PK': {'S': f"TAG#{b}"},
            'SK': {'S': pk},
            'BirdCountInFile': {'N': str(c)}
        })

    return {'statusCode':200, 'tags':counts}
