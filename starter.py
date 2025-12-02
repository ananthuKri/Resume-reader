import requests

# Upload PDF with auto-save enabled
with open('Namita.pdf', 'rb') as f:
    response = requests.post(
        'http://localhost:8000/parse-resume-file?save_to_file=true', 
        files={'file': f}
    )
    result = response.json()

print("✓ Success!")
print(f"✓ Saved to: {result.get('saved_file')}")
print(f"✓ Extracted {len(result['data'])} sections")