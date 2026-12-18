import json
import os
import boto3
from boto3.dynamodb.conditions import Key

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])

def lambda_handler(event, context):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    user_id = claims.get("sub", "demo-user")

    path_params = event.get("pathParameters") or {}
    deck_id = path_params.get("deckId") or path_params.get("deck_id") or path_params.get("id")

    # Fallback: parse deck_id directly from the request path if pathParameters is empty
    if not deck_id:
        raw_path = event.get("rawPath") or event.get("path") or ""
        parts = [p for p in raw_path.strip("/").split("/") if p]
        if len(parts) >= 2 and parts[-2] == "decks":
            deck_id = parts[-1]

    if deck_id:
        meta = table.get_item(Key={"PK": f"USER#{user_id}", "SK": f"DECK#{deck_id}"}).get("Item")
        study = table.get_item(Key={"PK": f"USER#{user_id}", "SK": f"DECK#{deck_id}#STUDY"}).get("Item")
        if not meta:
            return {
                "statusCode": 404,
                "headers": {"Access-Control-Allow-Origin": "*"},
                "body": json.dumps({"error": "Deck not found"}),
            }
        return {
            "statusCode": 200,
            "headers": {"Access-Control-Allow-Origin": "*"},
            "body": json.dumps({"meta": meta, "study": study}, default=str),
        }

    resp = table.query(
        KeyConditionExpression=Key("PK").eq(f"USER#{user_id}") & Key("SK").begins_with("DECK#")
    )
    decks = [item for item in resp.get("Items", []) if not item["SK"].endswith("#STUDY")]
    decks.sort(key=lambda x: x.get("created_at", ""), reverse=True)

    return {
        "statusCode": 200,
        "headers": {"Access-Control-Allow-Origin": "*"},
        "body": json.dumps({"decks": decks}, default=str),
    }