import json
import os
import time
import urllib.error
import urllib.request
import boto3

dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(os.environ["TABLE_NAME"])
GEMINI_API_KEY = os.environ["GEMINI_API_KEY"]

def lambda_handler(event, context):
    claims = event.get("requestContext", {}).get("authorizer", {}).get("jwt", {}).get("claims", {})
    user_id = claims.get("sub", "demo-user")
    body = json.loads(event.get("body") or "{}")

    path_params = event.get("pathParameters") or {}
    deck_id = path_params.get("deckId") or path_params.get("deckId")
    current_question = body.get("question", "")
    user_answer = body.get("answer", "")

    study_item = table.get_item(
        Key={"PK": f"USER#{user_id}", "SK": f"DECK#{deck_id}#STUDY"}
    ).get("Item", {})

    context_material = f"{study_item.get('raw_summary', '')}\n{study_item.get('cheatsheet_md', '')}"

    prompt = f"""You are a strict, encouraging university Viva Examiner.
Base all questions and grading strictly on this study material:
{context_material[:18000]}

{"Start the mock viva with an opening conceptual question." if not user_answer else f"Question asked: {current_question}\nStudent answer: {user_answer}\nGrade the answer (0-10) and ask the next follow-up question."}

Return ONLY valid JSON:
{{
  "score": <integer 0 to 10, or null if starting the session>,
  "rubric_feedback": {{
    "strengths": "What the student got right",
    "missing_concepts": "Key terms or logic missed",
    "ideal_answer": "Concise model answer"
  }},
  "next_question": "Next conceptual or applied viva question"
}}"""

    url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent?key={GEMINI_API_KEY}"
    payload = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"}
    }).encode("utf-8")

    req = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})

    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as res:
                data = json.loads(res.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            print("Gemini HTTP Error:", e.code, e.read().decode("utf-8", errors="ignore"))
            if e.code in (429, 503) and attempt < 4:
                time.sleep(2 * (attempt + 1))  # waits 2s, 4s, 6s, 8s
                continue
            raise

    raw_text = data["candidates"][0]["content"]["parts"][0]["text"].strip()
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[1].rsplit("```", 1)[0].strip()

    return {
        "statusCode": 200,
        "headers": {"Access-Control-Allow-Origin": "*"},
        "body": raw_text,
    }