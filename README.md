🚀 Resume Parser API

A production-ready FastAPI service that extracts clean, structured information from PDF resumes using LlamaParse.

Supports:

Public URL parsing (Google Drive, Dropbox, OneDrive)

File upload

Inline JSON output

Downloadable JSON

Smart extraction of all resume fields

✨ Features
🔍 Intelligent Resume Parsing

Extracts:

Name, Email, Phone

Summary / Objective

Education

Work Experience

Projects

Technical Skills

Certifications

Languages & Hobbies

Publications & More

🌐 Cloud Link Support

Works seamlessly with:

Google Drive share links

Dropbox

OneDrive

⚡ Developer Friendly

FastAPI auto-docs

Swagger UI

Thunder Client & Postman compatible

Fully structured JSON

Optional downloadable file

📁 Project Structure
📦 resume-parser-api
 ┣ 📜 resume_parser.py
 ┣ 📜 starter_final.py
 ┣ 📜 requirements.txt
 ┣ 📜 README.md
 ┗ 📜 .env

🔧 Installation
1️⃣ Clone the Repository
git clone https://github.com/your-username/resume-parser-api.git
cd resume-parser-api

2️⃣ Create Virtual Environment
python -m venv venv
venv\Scripts\activate      # Windows
source venv/bin/activate  # Mac/Linux

3️⃣ Install Dependencies
pip install -r requirements.txt

4️⃣ Add LlamaParse API Key

Create a .env file:

LLAMA_CLOUD_API_KEY=your_llama_parse_key


Get your key from: https://cloud.llamaindex.ai/

🚀 Run the API Server
python starter_final.py 8001


API base URL:

http://localhost:8001


Swagger Docs:

http://localhost:8001/docs

🧪 API Usage Guide
🟦 1. Parse Resume from URL (Swagger UI)

Go to: http://localhost:8001/docs

Select POST /parse-resume

Click Try it out

Enter:

{
  "url": "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"
}


Execute → Receive full structured JSON response ✔

🟧 2. Parse Resume from URL (Thunder Client)
Request
POST http://localhost:8001/parse-resume

Headers
Content-Type: application/json

Body (JSON)
{
  "url": "https://drive.google.com/file/d/FILE_ID/view?usp=sharing"
}


Works with Google Drive public links → API automatically converts to direct download.

🟩 3. Parse Uploaded Resume (File Upload)
Request
POST http://localhost:8001/parse-resume-file


Thunder → Body → Form-Data:

Key	Type	Value
file	File	Upload your PDF

Optional:

?attachment=true → Download JSON file

?save_to_file=true → Save JSON on server

📥 Download JSON Output

Force JSON file download from URL parsing:

http://localhost:8001/parse-resume?attachment=true

📌 Endpoints Summary
✔ POST /parse-resume
Input	Output
JSON { "url": "..." }	Parsed structured JSON
URL query ?url=...	Alternative
?attachment=true	Download JSON file
✔ POST /parse-resume-file
Input	Output
Uploaded PDF (multipart)	Parsed JSON
?save_to_file=true	Save on server
?attachment=true	Download JSON
✔ GET /

Basic API health status.

🧠 Example Output
{
  "success": true,
  "data": {
    "name": "John Doe",
    "email": "john@example.com",
    "phone": "9876543210",
    "education": [...],
    "experience": [...],
    "skills": {...}
  }
}

🛠 Tech Stack

FastAPI

Python 3.11+

LlamaParse

Uvicorn

Requests

Pydantic