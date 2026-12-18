import json
import os
import time
import urllib.parse
import urllib.request
import urllib.error
import boto3

s3 = boto3.client("s3")
textract = boto3.client("textract")
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-2.5-flash",
    "gemini-2.0-flash",
]

def extract_text_from_s3(bucket: str, key: str) -> str:
    head = s3.get_object(Bucket=bucket, Key=key, Range="bytes=0-15")["Body"].read()
    print(f"File header for {key}: {head!r}")

    is_pdf = head.startswith(b"%PDF")
    is_image = head.startswith(b"\x89PNG") or head.startswith(b"\xff\xd8\xff")

    if not is_pdf and not is_image:
        raise ValueError(
            f"Unsupported file format uploaded to {key}. Header: {head[:8]!r}. "
            "Please upload a standard unencrypted PDF, PNG, or JPEG."
        )

    if is_pdf:
        start_resp = textract.start_document_text_detection(
            DocumentLocation={"S3Object": {"Bucket": bucket, "Name": key}}
        )
        job_id = start_resp["JobId"]
        while True:
            result = textract.get_document_text_detection(JobId=job_id)
            status = result["JobStatus"]
            if status in ("SUCCEEDED", "FAILED"):
                break
            time.sleep(2)
        if status == "FAILED":
            raise RuntimeError(f"Textract failed: {result.get('StatusMessage')}")

        lines = []
        next_token = None
        while True:
            kwargs = {"JobId": job_id}
            if next_token:
                kwargs["NextToken"] = next_token
            page = textract.get_document_text_detection(**kwargs)
            for block in page.get("Blocks", []):
                if block["BlockType"] == "LINE":
                    lines.append(block["Text"])
            next_token = page.get("NextToken")
            if not next_token:
                break
        return "\n".join(lines)

    resp = textract.detect_document_text(
        Document={"S3Object": {"Bucket": bucket, "Name": key}}
    )
    return "\n".join(b["Text"] for b in resp.get("Blocks", []) if b["BlockType"] == "LINE")

def generate_study_kit(extracted_text: str, days: int = 4) -> dict:
    prompt = f"""You are an expert academic tutor. Analyze the following study notes and return ONLY valid JSON with no markdown fences:
{{
  "summary": "Concise 3-sentence overview of core topics",
  "cheatsheet_md": "High-yield markdown cheatsheet with formulas, definitions, and key rules",
  "flashcards": [
    {{"id": 1, "front": "Conceptual question", "back": "Clear, accurate answer", "difficulty": "medium"}}
  ],
  "revision_schedule": [
    {{"day": 1, "focus": "Topic name", "tasks": ["Active recall task 1", "Practice task 2"]}}
  ]
}}
Generate 8-12 flashcards and a {days}-day sprint revision schedule with EXACTLY {days} objects in "revision_schedule" (day 1 through day {days}).

NOTES:
{extracted_text[:28000]}
"""
    last_error = None

    for model_name in MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={GEMINI_API_KEY}"
        gen_config = {
            "temperature": 0.3,
            "responseMimeType": "application/json",
        }
        if model_name.startswith("gemini-3"):
            gen_config["thinkingConfig"] = {"thinkingLevel": "low"}

        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": gen_config,
        }).encode("utf-8")

        req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})

        for attempt in range(2):
            try:
                print(f"Trying model: {model_name} (attempt {attempt + 1})")
                with urllib.request.urlopen(req, timeout=90) as res:
                    data = json.loads(res.read().decode("utf-8"))
                raw_output = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                if raw_output.startswith("```"):
                    raw_output = raw_output.split("\n", 1)[1].rsplit("```", 1)[0].strip()
                return json.loads(raw_output)
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="ignore")
                print(f"Model {model_name} HTTP {e.code}: {err_body}")
                last_error = e
                if e.code in (429, 503):
                    time.sleep(3 * (attempt + 1))
                    continue
                break  # Move to next model on 404/400

    raise RuntimeError(f"All Gemini models failed. Last error: {last_error}")

def lambda_handler(event, context):
    for record in event["Records"]:
        bucket = record["s3"]["bucket"]["name"]
        key = urllib.parse.unquote_plus(record["s3"]["object"]["key"])
        parts = key.split("/")
        if len(parts) < 4:
            continue
        user_id, deck_id = parts[1], parts[2]

        # Read the user's chosen sprint days from DynamoDB (default to 4)
        deck_resp = table.get_item(
            Key={"PK": f"USER#{user_id}", "SK": f"DECK#{deck_id}"}
        )
        deck_item = deck_resp.get("Item", {})
        try:
            days = int(deck_item.get("days", 4))
        except (TypeError, ValueError):
            days = 4
        days = max(1, min(days, 30))

        extracted_text = extract_text_from_s3(bucket, key)
        study_kit = generate_study_kit(extracted_text, days)

        table.put_item(
            Item={
                "PK": f"USER#{user_id}",
                "SK": f"DECK#{deck_id}#STUDY",
                "raw_summary": study_kit["summary"],
                "cheatsheet_md": study_kit["cheatsheet_md"],
                "flashcards": study_kit["flashcards"],
                "revision_plan": study_kit["revision_schedule"],
            }
        )

        table.update_item(
            Key={"PK": f"USER#{user_id}", "SK": f"DECK#{deck_id}"},
            UpdateExpression="SET #s = :ready",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":ready": "READY"},
        )

    return {"statusCode": 200, "body": json.dumps({"status": "processed"})}
