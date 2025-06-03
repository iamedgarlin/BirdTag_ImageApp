import boto3
import os

sns = boto3.client('sns')

TOPIC_ARN = os.environ.get("TOPIC_ARN") or "arn:aws:sns:us-east-1:454014520964:birdy-tag-alerts"

def lambda_handler(event, context):
    # 假设从 event 里收到文件相关标签
    labels = event.get("labels", [])  # 示例：["crow", "sparrow"]

    for label in labels:
        response = sns.publish(
            TopicArn=TOPIC_ARN,
            Message=f"A new file with label '{label}' has been uploaded.",
            Subject="BirdTag Alert",
            MessageAttributes={
                "label": {
                    "DataType": "String",
                    "StringValue": label
                }
            }
        )
        print(f"Sent alert for label '{label}', message ID: {response['MessageId']}")

    return {
        "statusCode": 200,
        "body": f"Published {len(labels)} label alert(s)."
    }