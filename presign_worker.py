import json
import os
import uuid
import boto3
from datetime import datetime, timezone

s3 = boto3.client("s3")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])
BUCKET = os.environ["BUCKET_NAME"]

def lambda_handler(event, context):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    user_id = claims.get("sub", "demo-user")
    body = json.loads(event.get("body") or "{}")
    filename = body.get("fileName") or body.get("filename", "notes.pdf")
    title = body.get("title", filename)

    try:
        days = int(body.get("days", 4))
    except (TypeError, ValueError):
        days = 4
    days = max(1, min(days, 30))

    deck_id = str(uuid.uuid4())[:8]
    s3_key = f"uploads/{user_id}/{deck_id}/{filename}"

    upload_url = s3.generate_presigned_url(
        ClientMethod="put_object",
        Params={
            "Bucket": BUCKET,
            "Key": s3_key,
            "ContentType": body.get("contentType", "application/pdf"),
        },
        ExpiresIn=300,
    )

    table.put_item(
        Item={
            "PK": f"USER#{user_id}",
            "SK": f"DECK#{deck_id}",
            "deck_id": deck_id,
            "title": title,
            "s3_key": s3_key,
            "days": days,
            "status": "PROCESSING",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
    )

    return {
        "statusCode": 200,
        "headers": {"Access-Control-Allow-Origin": "*"},
        "body": json.dumps({
            "deckId": deck_id,
            "uploadUrl": upload_url,
            "s3Key": s3_key,
            "days": days,
        }),
    }
