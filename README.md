## ExamSprint AI

**ExamSprint AI** is a serverless study-kit generator and AI Mock Viva examiner built by **Team Nexora** for the **AWS Winter Hacks (Bharat Builds Tour)** hackathon. Upload lecture notes or PDFs/images and instantly get structured **Flashcards**, a **Cheatsheet**, a **7-Day Sprint Plan**, and an interactive **AI Mock Viva** examiner that asks questions and grades your answers.

**Live Demo:** [https://examsprintai.amplify.app](https://examsprintai.amplify.app)

---

## Features

* **Secure Authentication:** Sign up and sign in via **Amazon Cognito** with isolated per-user workspaces (`USER#{user_id}`).
* **Automated Document Ingestion:** Upload PDFs or images directly to **Amazon S3**; **Amazon Textract** extracts the text automatically.
* **AI Study Kit Generation:** Powered by **Google Gemini Flash** models (`gemini-3.5-flash-lite` → `gemini-2.5-flash` → `gemini-2.0-flash` automatic fallback to handle `429`/`503` rate limits).
  * **Flashcards** for rapid active recall
  * **Cheatsheet** summarizing key definitions and rules
  * **7-Day Sprint Plan** for structured exam revision
* **AI Mock Viva Examiner:** Interactive Q&A mode backed by `VivaWorker` that generates viva questions from your uploaded study material and grades your typed explanations with feedback.

---

## Architecture (Serverless on AWS — `ap-southeast-2`)

* **Frontend Hosting:** **AWS Amplify Hosting** (static `index.html`, deployed via `.zip` upload)
* **Authentication:** **Amazon Cognito** (JWT Authorizer on API Gateway)
* **API Layer:** **Amazon API Gateway** (`ExamSprintAPI`)
  * `POST /decks/{deckId}/viva` — AI Mock Viva question generation & grading
  * `GET /decks` / `GET /decks/{deckId}` — Fetch user study decks and content
* **Compute:** **AWS Lambda** (Python 3.12)
  * `PresignWorker` — Generates S3 presigned upload URLs
  * `IngestWorker` — Triggers **Amazon Textract** + **Gemini API** to build study kits
  * `DecksWorker` — Serves user decks from DynamoDB
  * `VivaWorker` — Handles AI Mock Viva questions and answer grading
* **Storage & Database:**
  * **Amazon S3** — Stores uploaded source notes/PDFs/images
  * **Amazon DynamoDB** (`ExamSprintData`) — Stores study decks, flashcards, cheatsheets, and sprint plans
* **Monitoring & Logging:** **Amazon CloudWatch**

---

## Project Structure

```text
examsprint-ai/
├── frontend/
│   └── index.html          # Single-page web app (hosted on AWS Amplify)
├── backend/
│   ├── PresignWorker/      # S3 presigned URL Lambda
│   ├── IngestWorker/       # Textract + Gemini study kit generator Lambda
│   ├── DecksWorker/        # DynamoDB deck retrieval Lambda
│   └── VivaWorker/         # Gemini AI Mock Viva examiner Lambda
└── README.md
