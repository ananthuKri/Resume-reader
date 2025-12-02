# starter_final.py
"""
Final Resume Parser API (stable, no-jinx) — fully featured

Features:
- POST /parse-resume
  * Accepts JSON body { "url": "https://..." } OR query param ?url=...
  * By default returns inline JSON (good for Swagger UI). Use ?attachment=true to get a downloadable .json file.
  * Accepts Google Drive / Dropbox / OneDrive share links and normalizes/downloads them correctly (handles Google Drive confirm token flow).
- POST /parse-resume-file
  * Accepts multipart file upload (key "file") and returns parsed JSON (or downloadable file with ?attachment=true)
  * Optional ?save_to_file=true to persist parsed JSON on server (filename: <original>_parsed.json).
- GET / health endpoint
- Clear, helpful HTTP errors when download fails or URL is not public

Usage:
- Put this file next to resume_parser.py (which must implement:
    parse_resume_with_llama(file_path) -> str,
    structure_resume(text) -> dict,
    save_json(data, filename) -> bool  (optional)
  )
- Create .env with LLAMA_CLOUD_API_KEY=your_key
- Run: python starter_final.py 8001
- Swagger UI: http://localhost:8001/docs
"""

from __future__ import annotations

import os
import sys
import json
import re
import tempfile
from pathlib import Path
from typing import Optional

import requests
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, UploadFile, File, Query, Body
from fastapi.responses import Response, JSONResponse
from pydantic import BaseModel, HttpUrl
import uvicorn

load_dotenv()
LLAMA_CLOUD_API_KEY = os.getenv("LLAMA_CLOUD_API_KEY")

# ---- IMPORT YOUR PARSER LOGIC (must exist in same folder) ----
# resume_parser.py must define:
#   parse_resume_with_llama(file_path) -> str
#   structure_resume(text) -> dict
#   save_json(data, filename) -> bool   (optional)
try:
    from resume_parser import parse_resume_with_llama, structure_resume, save_json  # type: ignore
except Exception as e:
    # Fail fast with clear message if imports are missing
    raise ImportError("Could not import required functions from resume_parser.py. "
                      "Ensure resume_parser.py is present and exposes parse_resume_with_llama, structure_resume, save_json (optional). "
                      f"Import error: {e}")


app = FastAPI(title="Resume Parser API (stable, Drive-friendly, inline JSON default)")


class ResumeURL(BaseModel):
    url: HttpUrl


# ----------------- Helper: Cloud link normalizer & downloader -----------------
def _extract_drive_file_id(url: str) -> Optional[str]:
    """Extract Google Drive file id from common URL patterns."""
    if not url:
        return None
    # pattern: /d/FILE_ID/
    m = re.search(r'/d/([a-zA-Z0-9_-]+)', url)
    if m:
        return m.group(1)
    # pattern: id=FILE_ID
    m2 = re.search(r'id=([a-zA-Z0-9_-]+)', url)
    if m2:
        return m2.group(1)
    return None


def _download_from_google_drive(file_id: str, dest_path: str, session: Optional[requests.Session] = None) -> str:
    """
    Download a Google Drive file by file_id, handling the confirm token flow for large files.
    Writes bytes to dest_path and returns dest_path.
    Raises HTTPException on failures.
    """
    s = session or requests.Session()
    base = "https://drive.google.com/uc?export=download"
    params = {"id": file_id}

    try:
        resp = s.get(base, params=params, stream=True, timeout=60)
        resp.raise_for_status()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed initial request to Google Drive: {e}")

    # Inspect headers / initial bytes to detect HTML preview
    content_type = resp.headers.get("Content-Type", "").lower()
    # Try to read a small chunk to inspect content
    body_start = b""
    try:
        body_start = resp.raw.read(2048, decode_content=True) or b""
    except Exception:
        # fallback to iter_content
        try:
            for chunk in resp.iter_content(chunk_size=2048):
                body_start = chunk
                break
        except Exception:
            body_start = b""

    looks_like_html = False
    if "text/html" in content_type:
        looks_like_html = True
    else:
        bs = (body_start or b"").lower()
        if bs.startswith(b'<!doctype') or b'<html' in bs:
            looks_like_html = True

    if looks_like_html:
        # Try to extract confirm token from HTML or cookies
        text = resp.text if hasattr(resp, "text") else (body_start.decode(errors="ignore") if body_start else "")
        token = None
        # pattern: confirm=TOKEN
        m = re.search(r"confirm=([0-9A-Za-z_-]+)", text)
        if m:
            token = m.group(1)
        # alternate: name="confirm" value="TOKEN"
        if not token:
            m2 = re.search(r'name="confirm" value="([0-9A-Za-z_-]+)"', text)
            if m2:
                token = m2.group(1)
        # cookie based token
        if not token:
            for k, v in resp.cookies.items():
                if k.startswith("download_warning") or k.startswith("warning"):
                    token = v
                    break

        if not token:
            raise HTTPException(status_code=400, detail=(
                "Google Drive returned a preview/HTML page instead of raw file. "
                "Ensure the file is publicly shared ('Anyone with the link can view') or upload the PDF directly."
            ))

        # Re-request with confirm token
        params = {"id": file_id, "confirm": token}
        try:
            resp2 = s.get(base, params=params, stream=True, timeout=60)
            resp2.raise_for_status()
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to download from Google Drive after confirm token: {e}")

        ctype2 = resp2.headers.get("Content-Type", "").lower()
        if "text/html" in ctype2:
            raise HTTPException(status_code=400, detail=(
                "Google Drive returned HTML even after confirm token — file may be restricted or not publicly shared."
            ))

        # Save response stream to file
        try:
            with open(dest_path, "wb") as fh:
                for chunk in resp2.iter_content(chunk_size=32768):
                    if chunk:
                        fh.write(chunk)
            return dest_path
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to save Google Drive file: {e}")

    else:
        # Looks like raw content — save it (we may have read a small chunk already)
        try:
            with open(dest_path, "wb") as fh:
                if body_start:
                    fh.write(body_start)
                for chunk in resp.iter_content(chunk_size=32768):
                    if chunk:
                        fh.write(chunk)
            return dest_path
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to save Google Drive file: {e}")


def download_pdf_from_url(url: str) -> str:
    """
    Robust downloader that:
      - Normalizes Google Drive / Dropbox / OneDrive links
      - Handles Google Drive confirm token flow
      - Returns path to a temporary .pdf file
      - Raises HTTPException with clear messages on error
    """
    if not url:
        raise HTTPException(status_code=400, detail="Empty URL provided")

    url = url.strip()

    # 1) Google Drive special handling
    if "drive.google.com" in url:
        file_id = _extract_drive_file_id(url)
        if not file_id:
            raise HTTPException(status_code=400, detail=(
                "Could not extract Google Drive file ID. Provide a link like "
                "https://drive.google.com/file/d/<FILE_ID>/view or https://drive.google.com/open?id=<FILE_ID>."
            ))
        # prepare temp file
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            tmp_path = tmp.name
        return _download_from_google_drive(file_id, tmp_path, session=requests.Session())

    # 2) Dropbox: switch dl=0 -> dl=1 to force download
    if "dropbox.com" in url and "dl=0" in url:
        url = url.replace("dl=0", "dl=1")

    # 3) OneDrive: attempt to add download=1 if not present (best-effort)
    if "onedrive.live.com" in url and "download=1" not in url:
        url = url + ("&" if "?" in url else "?") + "download=1"

    # 4) Regular download flow
    try:
        resp = requests.get(url, stream=True, allow_redirects=True, timeout=60)
        resp.raise_for_status()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to download file: {e}")

    ctype = (resp.headers.get("Content-Type") or "").lower()
    if "text/html" in ctype:
        raise HTTPException(status_code=400, detail=(
            f"URL returned HTML (Content-Type: {ctype}). Likely a preview or permission page. "
            "Make sure the link is a direct-download URL and the file is publicly shared."
        ))

    # Save to temp file
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            for chunk in resp.iter_content(chunk_size=32768):
                if chunk:
                    tmp.write(chunk)
            return tmp.name
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to save downloaded file: {e}")


# ----------------- End downloader -----------------


# ----------------- API endpoints -----------------
@app.post("/parse-resume", response_class=Response)
async def parse_resume_api(
    resume_url_body: Optional[ResumeURL] = Body(default=None),
    url: Optional[str] = Query(None, description="Public URL of the PDF (alternative to JSON body)"),
    attachment: bool = Query(False, description="If true, return a downloadable .json file; else inline JSON")
):
    """
    Parse resume from a public URL and return parsed JSON.
    Accepts JSON body: { "url": "https://..." } OR query param ?url=...
    Use ?attachment=true to receive a downloadable .json file; default is inline JSON.
    """
    if not LLAMA_CLOUD_API_KEY:
        raise HTTPException(status_code=500, detail="LLAMA_CLOUD_API_KEY not configured in .env")

    final_url = None
    if resume_url_body is not None:
        final_url = str(resume_url_body.url)
    elif url:
        final_url = url

    if not final_url:
        raise HTTPException(status_code=422, detail=(
            "Missing required 'url'. Provide JSON body {\"url\":\"...\"} or query parameter ?url=..."
        ))

    temp_file = None
    try:
        temp_file = download_pdf_from_url(final_url)

        # parse using your existing parser function
        text = parse_resume_with_llama(temp_file)
        if not text:
            raise HTTPException(status_code=500, detail="Failed to extract text from PDF")

        resume_data = structure_resume(text)
        if resume_data is None:
            raise HTTPException(status_code=500, detail="Failed to structure resume data")

        payload = {"success": True, "data": resume_data}
        filename = f"{Path(temp_file).stem}_parsed.json"

        if attachment:
            # return downloadable attachment
            body = json.dumps(payload, ensure_ascii=False, indent=2)
            headers = {
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Type": "application/json; charset=utf-8",
            }
            return Response(content=body, media_type="application/json", headers=headers)

        # inline JSON
        return JSONResponse(content=payload)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing resume: {e}")
    finally:
        if temp_file and os.path.exists(temp_file):
            try:
                os.unlink(temp_file)
            except Exception:
                pass


@app.post("/parse-resume-file", response_class=Response)
async def parse_resume_file(
    file: UploadFile = File(...),
    save_to_file: bool = Query(False, description="Save parsed JSON on server"),
    attachment: bool = Query(False, description="If true, return a downloadable file; else inline JSON")
):
    """
    Upload a PDF file (multipart/form-data) and get parsed JSON back.
    Query params:
      - save_to_file=true  -> also save parsed JSON to server disk
      - attachment=true    -> return downloadable .json file; else inline JSON
    """
    if not LLAMA_CLOUD_API_KEY:
        raise HTTPException(status_code=500, detail="LLAMA_CLOUD_API_KEY not configured in .env")

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    temp_file = None
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            content = await file.read()
            tmp.write(content)
            temp_file = tmp.name

        text = parse_resume_with_llama(temp_file)
        if not text:
            raise HTTPException(status_code=500, detail="Failed to extract text from PDF")

        resume_data = structure_resume(text)
        if resume_data is None:
            raise HTTPException(status_code=500, detail="Failed to structure resume data")

        payload = {"success": True, "data": resume_data}

        if save_to_file:
            out_name = f"{Path(file.filename).stem}_parsed.json"
            try:
                save_json(resume_data, out_name)
                payload["saved_file"] = out_name
            except Exception:
                payload["saved_file_error"] = "Failed to save on server"

        filename = f"{Path(file.filename).stem}_parsed.json"
        if attachment:
            body = json.dumps(payload, ensure_ascii=False, indent=2)
            headers = {
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Type": "application/json; charset=utf-8",
            }
            return Response(content=body, media_type="application/json", headers=headers)

        return JSONResponse(content=payload)

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error processing uploaded resume: {e}")
    finally:
        if temp_file and os.path.exists(temp_file):
            try:
                os.unlink(temp_file)
            except Exception:
                pass


@app.get("/")
async def root():
    return {"status": "online", "service": "Resume Parser API (inline JSON by default)"}


# ----------------- Run server -----------------
if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8001
    print(f"Starting Resume Parser API on http://localhost:{port} (docs at /docs)")
    uvicorn.run(app, host="0.0.0.0", port=port)
