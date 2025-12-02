import os
import sys
import json
import re
from pathlib import Path
from llama_parse import LlamaParse
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File
from pydantic import BaseModel, HttpUrl
import requests
import tempfile
import uvicorn

load_dotenv()
LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY")

# Initialize FastAPI app
app = FastAPI(title="Resume Parser API")

class ResumeURL(BaseModel):
    url: HttpUrl

def download_pdf_from_url(url: str) -> str:
    """Download PDF from URL and return temporary file path"""
    try:
        response = requests.get(url, timeout=30)
        response.raise_for_status()
        
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
            tmp_file.write(response.content)
            return tmp_file.name
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to download PDF: {str(e)}")

def parse_resume_with_llama(file_path):
    """Parse resume using Llama Parser"""
    try:
        print(f"📄 Parsing document...............")
        
        parser = LlamaParse(
            api_key=LLAMA_CLOUD_API_KEY,
            result_type="markdown",
            verbose=False,
            language="en"
        )
        
        documents = parser.load_data(file_path)
        full_text = "\n".join([doc.text for doc in documents])
        
        print(f"✓ Extracted {len(full_text)} characters\n")
        return full_text
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return None

def clean_text(text):
    """Remove markdown formatting"""
    text = re.sub(r'\*\*', '', text)
    text = re.sub(r'\*', '', text)
    text = re.sub(r'__', '', text)
    text = re.sub(r'_', '', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def extract_contact_info(text):
    """Extract all contact information"""
    info = {}
    
    lines = [l.strip() for l in text.split('\n') if l.strip()]
    for line in lines[:10]:
        cleaned = clean_text(line)
        words = cleaned.split()
        if 2 <= len(words) <= 4 and not any(c in cleaned for c in ['@', '|', 'http']):
            if not any(kw in cleaned.lower() for kw in ['resume', 'cv', 'summary', 'detail', 'software']):
                info['name'] = cleaned
                break
    
    emails = re.findall(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', text)
    if emails:
        info['email'] = emails[0]
    
    phones = re.findall(r'\b\d{10}\b', text)
    if phones:
        info['phone'] = phones[0]
    
    location_match = re.search(r'\b(Kochi|Kerala|Thiruvananthapuram|Bangalore|Mumbai|Delhi|Chennai|Hyderabad)\b', text, re.I)
    if location_match:
        info['location'] = location_match.group(0)
    
    linkedin = re.findall(r'linkedin\.com/in/[^\s,|]+', text)
    if linkedin:
        info['linkedin'] = f"https://{linkedin[0]}"
    
    github = re.findall(r'github\.com/[^\s,|]+', text)
    if github:
        info['github'] = f"https://{github[0]}"
    
    return info

def extract_summary(text):
    """Extract summary/objective section"""
    summary_pattern = r'(?:Summary|Objective|Profile)[\s:]*\n+((?:(?!(?:Education|Experience|Project|Skill|Certification)).)+)'
    match = re.search(summary_pattern, text, re.I | re.DOTALL)
    
    if match:
        summary = match.group(1).strip()
        summary = clean_text(summary)
        paragraphs = [p.strip() for p in summary.split('\n') if p.strip()]
        if paragraphs:
            return paragraphs[0]
    return None

def extract_education(text):
    """Extract education details"""
    education = []
    
    edu_pattern = r'(?:Educational?\s+Qualification|Education)[\s:]*\n+((?:(?!(?:Project|Work\s+Experience|Experience|Skill|Certification)).)+)'
    match = re.search(edu_pattern, text, re.I | re.DOTALL)
    
    if match:
        edu_text = match.group(1)
        lines = [l.strip() for l in edu_text.split('\n') if l.strip()]
        
        current_edu = {}
        for line in lines:
            cleaned = clean_text(line)
            
            if re.search(r'(MCA|BCA|B\.?Tech|M\.?Tech|MBA|Bachelor|Master|PhD|B\.?S\.?|M\.?S\.?)', cleaned, re.I):
                if current_edu:
                    education.append(current_edu)
                current_edu = {'degree': cleaned}
            
            elif 'University' in cleaned or 'College' in cleaned or 'Institute' in cleaned or 'Vidyapeetham' in cleaned:
                current_edu['institution'] = cleaned
            
            elif re.search(r'\d{4}\s*[–-]\s*\d{4}', cleaned):
                current_edu['duration'] = cleaned
            
            elif 'CGPA' in cleaned or 'GPA' in cleaned or '%' in cleaned:
                current_edu['grade'] = cleaned
        
        if current_edu:
            education.append(current_edu)
    
    return education if education else None

def extract_experience(text):
    """Extract work experience"""
    experience = []
    
    exp_pattern = r'(?:Work\s+Experience|Experience|Employment)[\s:]*\n+((?:(?!(?:Project|Education|Skill|Certification|Publication)).)+)'
    match = re.search(exp_pattern, text, re.I | re.DOTALL)
    
    if match:
        exp_text = match.group(1)
        lines = [l.strip() for l in exp_text.split('\n') if l.strip()]
        
        current_exp = {}
        for line in lines:
            cleaned = clean_text(line)
            
            if (('–' in cleaned or ' - ' in cleaned) and 
                ('Intern' in cleaned or 'Engineer' in cleaned or 'Developer' in cleaned)):
                if current_exp and 'position' in current_exp:
                    experience.append(current_exp)
                
                parts = re.split(r'[–-]', cleaned)
                current_exp = {
                    'position': parts[0].strip(),
                    'company': parts[1].strip() if len(parts) > 1 else '',
                    'responsibilities': []
                }
            
            elif 'India' in cleaned or 'Location:' in cleaned:
                if 'location' not in current_exp:
                    current_exp['location'] = cleaned.replace('Location:', '').strip()
            
            elif 'Present' in cleaned or re.search(r'\d{4}', cleaned):
                if 'duration' not in current_exp:
                    current_exp['duration'] = cleaned.replace('Duration:', '').strip()
            
            elif cleaned.startswith('•') or (current_exp and 'position' in current_exp):
                resp = cleaned.lstrip('•- ').strip()
                if resp and len(resp) > 20:
                    current_exp['responsibilities'].append(resp)
        
        if current_exp and 'position' in current_exp:
            experience.append(current_exp)
    
    return experience if experience else None

def extract_projects(text):
    """Extract projects"""
    projects = []
    
    proj_pattern = r'(?:Projects?)[\s:]*\n+((?:(?!(?:Work\s+Experience|Experience|Education|Skill|Certification|Publication)).)+)'
    match = re.search(proj_pattern, text, re.I | re.DOTALL)
    
    if match:
        proj_text = match.group(1)
        lines = [l.strip() for l in proj_text.split('\n') if l.strip()]
        
        current_proj = {}
        in_project = False
        
        for line in lines:
            cleaned = clean_text(line)
            
            # Check if this is a new project title (starts with # or numbered)
            if (cleaned.startswith('#') or 
                re.match(r'^\d+\.', cleaned) or 
                (not in_project and not any(kw in cleaned.lower() for kw in 
                    ['duration', 'tech stack', 'technologies', 'individual', 'team', 'group'])
                 and len(cleaned.split()) <= 10)):
                
                # Save previous project if exists
                if current_proj and 'title' in current_proj:
                    projects.append(current_proj)
                
                # Start new project
                title = re.sub(r'^#\s*|\d+\.\s*|\•\s*', '', cleaned)
                current_proj = {
                    'title': title,
                    'description': []
                }
                in_project = True
            
            # Duration line
            elif re.search(r'\d+\s*(Month|Week|Year)', cleaned, re.I):
                current_proj['duration'] = cleaned.replace('Duration:', '').strip()
            
            # Tech Stack line
            elif 'Tech Stack' in cleaned or 'Technologies' in cleaned:
                tech_stack = cleaned.split(':', 1)[1].strip() if ':' in cleaned else cleaned
                current_proj['tech_stack'] = tech_stack
            
            # Project type
            elif 'Individual Project' in cleaned or 'Team Project' in cleaned or 'Group Project' in cleaned:
                current_proj['type'] = cleaned
            
            # Description lines
            elif in_project and current_proj:
                desc = cleaned.lstrip('•-# ').strip()
                # Only add as description if it's a substantial line and not empty
                if desc and len(desc) > 15:
                    current_proj['description'].append(desc)
        
        # Don't forget the last project
        if current_proj and 'title' in current_proj:
            projects.append(current_proj)
    
    return projects if projects else None

def extract_skills(text):
    """Extract technical skills"""
    skills = {}
    
    skill_pattern = r'(?:Technical\s+Skills?|Skills?)[\s:]*\n+((?:(?!(?:Interpersonal|Computer\s+Skills|Experience|Education|Project|Certification|Publication)).)+)'
    match = re.search(skill_pattern, text, re.I | re.DOTALL)
    
    if match:
        skill_text = match.group(1)
        lines = [l.strip() for l in skill_text.split('\n') if l.strip()]
        
        for line in lines:
            cleaned = clean_text(line)
            
            if ':' in cleaned:
                parts = cleaned.split(':', 1)
                category = parts[0].strip()
                skill_list = [s.strip() for s in parts[1].split(',') if s.strip()]
                
                if skill_list:
                    skills[category] = skill_list
    
    return skills if skills else None

def extract_certifications(text):
    """Extract certifications"""
    certs = []
    
    cert_pattern = r'(?:Certifications?)[\s:]*\n+((?:(?!(?:Experience|Education|Project|Skill|Publication|Interpersonal|Language|Hobbies)).)+)'
    match = re.search(cert_pattern, text, re.I | re.DOTALL)
    
    if match:
        cert_text = match.group(1)
        lines = [l.strip() for l in cert_text.split('\n') if l.strip()]
        
        for line in lines:
            cleaned = clean_text(line)
            if cleaned and len(cleaned) > 10:
                cleaned = cleaned.lstrip('•- ').strip()
                certs.append(cleaned)
    
    return certs if certs else None

def extract_publications(text):
    """Extract publications"""
    pubs = []
    
    pub_pattern = r'(?:Publications?)[\s:]*\n+((?:(?!(?:Experience|Education|Project|Skill|Certification|Interpersonal|Language|Hobbies)).)+)'
    match = re.search(pub_pattern, text, re.I | re.DOTALL)
    
    if match:
        pub_text = match.group(1)
        lines = [l.strip() for l in pub_text.split('\n') if l.strip()]
        
        for line in lines:
            cleaned = clean_text(line)
            if cleaned and len(cleaned) > 20:
                cleaned = cleaned.lstrip('•- ').strip()
                pubs.append(cleaned)
    
    return pubs if pubs else None

def extract_languages(text):
    """Extract languages known"""
    langs = []
    
    lang_pattern = r'(?:Languages?\s+Known)[\s:]*\n+((?:(?!(?:Experience|Education|Project|Skill|Certification|Publication|Hobbies)).)+)'
    match = re.search(lang_pattern, text, re.I | re.DOTALL)
    
    if match:
        lang_text = match.group(1)
        lines = [l.strip() for l in lang_text.split('\n') if l.strip()]
        
        for line in lines:
            cleaned = clean_text(line)
            if cleaned:
                parts = re.split(r'[•,|]', cleaned)
                langs.extend([p.strip() for p in parts if p.strip() and len(p.strip()) > 1])
    
    return langs if langs else None

def extract_hobbies(text):
    """Extract hobbies and interests"""
    hobbies = []
    
    hobby_pattern = r'(?:Hobbies?\s*(?:&|and)?\s*Interests?)[\s:]*\n+((?:(?!(?:Experience|Education|Project|Skill|Certification|Publication|Language)).)+)'
    match = re.search(hobby_pattern, text, re.I | re.DOTALL)
    
    if match:
        hobby_text = match.group(1)
        lines = [l.strip() for l in hobby_text.split('\n') if l.strip()]
        
        for line in lines:
            cleaned = clean_text(line)
            if cleaned:
                parts = re.split(r'[•,|]', cleaned)
                hobbies.extend([p.strip() for p in parts if p.strip() and len(p.strip()) > 2])
    
    return hobbies if hobbies else None

def extract_interpersonal_skills(text):
    """Extract interpersonal/soft skills"""
    skills = []
    
    skill_pattern = r'(?:Interpersonal\s+Skills?|Soft\s+Skills?)[\s:]*\n+((?:(?!(?:Experience|Education|Project|Technical|Certification|Publication|Language|Hobbies)).)+)'
    match = re.search(skill_pattern, text, re.I | re.DOTALL)
    
    if match:
        skill_text = match.group(1)
        lines = [l.strip() for l in skill_text.split('\n') if l.strip()]
        
        for line in lines:
            cleaned = clean_text(line)
            if cleaned:
                parts = re.split(r'[•,|]', cleaned)
                skills.extend([p.strip() for p in parts if p.strip() and len(p.strip()) > 2])
    
    return skills if skills else None

def structure_resume(text):
    """Main function to structure the resume"""
    print("🔍 Extracting structured data...\n")
    
    resume = {}
    
    contact = extract_contact_info(text)
    if contact:
        resume.update(contact)
    
    summary = extract_summary(text)
    if summary:
        resume['summary'] = summary
    
    education = extract_education(text)
    if education:
        resume['education'] = education
    
    experience = extract_experience(text)
    if experience:
        resume['experience'] = experience
    
    projects = extract_projects(text)
    if projects:
        resume['projects'] = projects
    
    skills = extract_skills(text)
    if skills:
        resume['technical_skills'] = skills
    
    certs = extract_certifications(text)
    if certs:
        resume['certifications'] = certs
    
    pubs = extract_publications(text)
    if pubs:
        resume['publications'] = pubs
    
    interpersonal = extract_interpersonal_skills(text)
    if interpersonal:
        resume['interpersonal_skills'] = interpersonal
    
    languages = extract_languages(text)
    if languages:
        resume['languages'] = languages
    
    hobbies = extract_hobbies(text)
    if hobbies:
        resume['hobbies'] = hobbies
    
    print(f"✓ Extracted {len(resume)} sections\n")
    return resume

def save_json(data, output_path):
    """Save to JSON file"""
    try:
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
        print(f"✓ Saved to {output_path}")
        return True
    except Exception as e:
        print(f"✗ Error saving: {e}")
        return False

def print_summary(data, indent=0):
    """Print structured summary"""
    for key, value in data.items():
        if isinstance(value, dict):
            print("  " * indent + f"▸ {key}:")
            print_summary(value, indent + 1)
        elif isinstance(value, list):
            print("  " * indent + f"▸ {key}: ({len(value)} items)")
            for item in value[:2]:
                if isinstance(item, dict):
                    for k, v in item.items():
                        print("  " * (indent + 1) + f"  {k}: {str(v)[:60]}")
                else:
                    print("  " * (indent + 1) + f"  • {str(item)[:70]}")
            if len(value) > 2:
                print("  " * (indent + 1) + f"  ... and {len(value) - 2} more")
        else:
            print("  " * indent + f"▸ {key}: {str(value)[:70]}")

@app.post("/parse-resume")
async def parse_resume_api(resume_url: ResumeURL):
    """
    API endpoint to parse resume from URL
    
    Example request:
    {
        "url": "https://example.com/resume.pdf"
    }
    """
    if not LLAMA_CLOUD_API_KEY:
        raise HTTPException(status_code=500, detail="LLAMA_CLOUD_API_KEY not configured")
    
    temp_file = None
    try:
        temp_file = download_pdf_from_url(str(resume_url.url))
        
        text = parse_resume_with_llama(temp_file)
        if not text:
            raise HTTPException(status_code=500, detail="Failed to extract text from PDF")
        
        resume_data = structure_resume(text)
        
        if not resume_data:
            raise HTTPException(status_code=500, detail="Failed to structure resume data")
        
        return {
            "success": True,
            "data": resume_data
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing resume: {str(e)}")
    finally:
        if temp_file and os.path.exists(temp_file):
            try:
                os.unlink(temp_file)
            except:
                pass

@app.post("/parse-resume-file")
async def parse_resume_file(file: UploadFile = File(...), save_to_file: bool = False):
    """
    API endpoint to parse resume from uploaded file
    
    Upload a PDF file directly
    Set save_to_file=true in query params to save result to JSON file
    """
    if not LLAMA_CLOUD_API_KEY:
        raise HTTPException(status_code=500, detail="LLAMA_CLOUD_API_KEY not configured")
    
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")
    
    temp_file = None
    try:
        # Save uploaded file to temporary location
        with tempfile.NamedTemporaryFile(delete=False, suffix='.pdf') as tmp_file:
            content = await file.read()
            tmp_file.write(content)
            temp_file = tmp_file.name
        
        text = parse_resume_with_llama(temp_file)
        if not text:
            raise HTTPException(status_code=500, detail="Failed to extract text from PDF")
        
        resume_data = structure_resume(text)
        
        if not resume_data:
            raise HTTPException(status_code=500, detail="Failed to structure resume data")
        
        result = {
            "success": True,
            "data": resume_data
        }
        
        # Optionally save to file on server
        if save_to_file:
            output_filename = f"{Path(file.filename).stem}_parsed.json"
            save_json(resume_data, output_filename)
            result["saved_file"] = output_filename
        
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing resume: {str(e)}")
    finally:
        if temp_file and os.path.exists(temp_file):
            try:
                os.unlink(temp_file)
            except:
                pass

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "online",
        "service": "Resume Parser API",
        "endpoints": {
            "parse_from_url": "/parse-resume (POST) - Send JSON with 'url' field",
            "parse_from_file": "/parse-resume-file (POST) - Upload PDF file directly"
        }
    }

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--api":
        port = int(sys.argv[2]) if len(sys.argv) > 2 else 8000
        print(f"\n🚀 Starting Resume Parser API on http://localhost:{port}")
        print(f"📖 API Docs: http://localhost:{port}/docs\n")
        uvicorn.run(app, host="0.0.0.0", port=port)
    else:
        print("\n" + "="*60)
        print("RESUME PARSER")
        print("="*60 + "\n")
        
        if not LLAMA_CLOUD_API_KEY:
            print("✗ Error: LLAMA_CLOUD_API_KEY not found!")
            print("\n1. Create .env file")
            print("2. Add: LLAMA_CLOUD_API_KEY=your-key")
            print("3. Get key: https://cloud.llamaindex.ai/\n")
            sys.exit(1)
        
        if len(sys.argv) < 2:
            print("CLI Usage: python resume_parser.py <file.pdf> [output.json]")
            print("API Usage: python resume_parser.py --api [port]")
            print("\nExamples:")
            print("  python resume_parser.py resume.pdf")
            print("  python resume_parser.py --api 8000\n")
            sys.exit(1)
        
        input_file = sys.argv[1]
        output_file = sys.argv[2] if len(sys.argv) > 2 else "resume_data.json"
        
        if not Path(input_file).exists():
            print(f"✗ File not found: {input_file}\n")
            sys.exit(1)
        
        text = parse_resume_with_llama(input_file)
        if not text:
            sys.exit(1)
        
        resume_data = structure_resume(text)
        
        if resume_data:
            print("="*60)
            print("EXTRACTED DATA")
            print("="*60 + "\n")
            print_summary(resume_data)
            print("\n" + "="*60 + "\n")
            
            save_json(resume_data, output_file)
            print(f"\n✓ Complete! Check {output_file}\n")
        else:
            print("✗ Failed to extract data\n")
            sys.exit(1)