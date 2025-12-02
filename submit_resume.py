# submit_resume.py
import sys
import json
import requests
from pathlib import Path

def save_response_content(resp, out_path: Path):
    """
    Save response content to file. Works for attachment or inline JSON.
    """
    # write bytes directly to preserve exact server response
    with out_path.open("wb") as fh:
        fh.write(resp.content)
    print(f"✓ Saved API response to {out_path.resolve()}")

def post_file(server_base: str, pdf_path: str, save_to_file: bool = False, api_token: str | None = None):
    """
    POST PDF file to server_base/parse-resume-file
    Saves whatever the server returned (attachment or JSON) to api_response.json
    """
    server_base = server_base.rstrip('/')
    url = server_base + "/parse-resume-file"
    params = {"save_to_file": "true"} if save_to_file else {}
    headers = {}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    with open(pdf_path, "rb") as f:
        resp = requests.post(url, files={"file": f}, params=params, headers=headers, timeout=60)
    resp.raise_for_status()
    out = Path("api_response.json")
    save_response_content(resp, out)
    # Try to also pretty-print number of keys (best-effort)
    try:
        data = resp.json()
        print(f"✓ Server returned JSON with top-level keys: {list(data.keys())}")
    except Exception:
        print("⚠️ Server response is not valid JSON (saved raw content).")
    return resp

def post_url(server_base: str, pdf_url: str, api_token: str | None = None):
    """
    POST JSON { "url": "..." } to server_base/parse-resume
    Saves whatever server returns to api_response.json
    """
    server_base = server_base.rstrip('/')
    url = server_base + "/parse-resume"
    headers = {"Content-Type": "application/json"}
    if api_token:
        headers["Authorization"] = f"Bearer {api_token}"

    resp = requests.post(url, json={"url": pdf_url}, headers=headers, timeout=60)
    resp.raise_for_status()
    out = Path("api_response.json")
    save_response_content(resp, out)
    try:
        data = resp.json()
        print(f"✓ Server returned JSON with top-level keys: {list(data.keys())}")
    except Exception:
        print("⚠️ Server response is not valid JSON (saved raw content).")
    return resp

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage:")
        print("  python submit_resume.py file <server_base_url> <local_pdf_path> [save_to_file(true|false)] [api_token]")
        print("  python submit_resume.py url  <server_base_url> <pdf_url> [api_token]")
        sys.exit(1)

    mode = sys.argv[1]
    server = sys.argv[2]

    try:
        if mode == "file":
            pdf = sys.argv[3]
            save_flag = sys.argv[4].lower() == "true" if len(sys.argv) > 4 else False
            token = sys.argv[5] if len(sys.argv) > 5 else None
            post_file(server, pdf, save_flag, token)
        elif mode == "url":
            pdf_url = sys.argv[3]
            token = sys.argv[4] if len(sys.argv) > 4 else None
            post_url(server, pdf_url, token)
        else:
            raise ValueError("mode must be 'file' or 'url'")

    except Exception as e:
        print("✗ Error:", e)
        sys.exit(1)
