# 🚀 Resume Parser API

A production-ready Resume Parsing API built with FastAPI, Python 3.11, and LlamaParse.
It extracts structured information from PDF resumes via file upload or public URL (Google Drive supported).

## ✨ Features
🔍 Smart Resume Extraction

### Extracts:

Name

Contact Info

Summary / Objective

Education

Experience

Projects

Technical Skills

Soft Skills

Certifications

Publications

Languages

Hobbies

More…

### 🌐 URL Support

Google Drive (auto direct-download conversion)

Dropbox

OneDrive

Any public PDF URL

### 🧾 Flexible Output

Inline JSON (default)

Downloadable JSON (?attachment=true)

### 🧰 Developer Friendly

Swagger UI

Works with Thunder Client / Postman

Stable error handling

### 📂 Project Structure
📦 resume-parser-api
 ┣ 📜 starter_final.py        # API server (FastAPI)
 ┣ 📜 resume_parser.py        # Parsing logic
 ┣ 📜 requirements.txt
 ┣ 📜 README.md
 ┗ 📜 .env

### 🛠 Installation
1️⃣ Clone Repository
git clone https://github.com/your-username/resume-parser-api.git
cd resume-parser-api

2️⃣ Create Virtual Environment
python -m venv venv
venv\Scripts\activate      # Windows
source venv/bin/activate   # macOS/Linux

3️⃣ Install Requirements
pip install -r requirements.txt

4️⃣ Add .env File
LLAMA_CLOUD_API_KEY=your_llama_parse_key

### 🚀 Running the Server
python starter_final.py 8001


### Server:

http://localhost:8001


### Swagger UI:

http://localhost:8001/docs

### 🧪 API Usage
## 🔵 1. Parse Resume From URL (Swagger UI)

Open: http://localhost:8001/docs

Select POST → /parse-resume

Click Try it out

Enter this JSON:

{
  "url": "https://www.w3.org/WAI/ER/tests/xhtml/testfiles/resources/pdf/dummy.pdf"
}


Execute → Receive formatted JSON

## 🟣 2. Parse Resume From URL (Thunder Client)
POST
http://localhost:8001/parse-resume

Headers
Content-Type: application/json

Body → JSON
{
  "url": "https://drive.google.com/file/d/FILE_ID/view?usp=sharing"
}


✨ Auto-handles Google Drive confirm token

## 🟢 3. Upload a Resume File
POST
http://localhost:8001/parse-resume-file

Body → form-data
Key	Type	Value
file	File	Upload your .pdf resume
Optional queries

?attachment=true → Download JSON

?save_to_file=true → Save output on server

### 📥 JSON Download Option

Force download:

http://localhost:8001/parse-resume?attachment=true

#### 📌 API Endpoints Summary
✔ POST /parse-resume
Input	Type	Description
url	JSON Body	Public PDF URL
attachment	Query	Forces file download
✔ POST /parse-resume-file
Input	Type	Description
file	form-data	PDF upload
save_to_file	Query	Save output
attachment	Query	Download output
✔ GET /

Health check endpoint

#### 🧠 Example JSON Output
{
  "success": true,
  "data": {
    "name": "John Doe",
    "email": "john@gmail.com",
    "education": [...],
    "experience": [...],
    "skills": {...}
  }
}

## 🧰 Tech Stack
Component	Technology
API	FastAPI
Parser	LlamaParse
Language	Python 3.11+
Output	JSON
Server	Uvicorn