import requests
import uuid
import time

base = "http://127.0.0.1:5000"
s = requests.Session()

random_id = uuid.uuid4().hex[:8]
email = f"test_{random_id}@example.com"
password = "password123"
name = f"TestUser_{random_id}"

print("Signing up user...", email)
r = s.post(base + "/signup", json={"name": name, "email": email, "password": password}, timeout=30)
print("signup ->", r.status_code, r.text)

print("Logging in...")
r = s.post(base + "/login", json={"email": email, "password": password}, timeout=30)
print("login ->", r.status_code, r.text)

# Sample video that often has captions
video_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
question = "Who performed this song?"

print("Posting /ask...")
r = s.post(base + "/ask", json={"video_url": video_url, "question": question, "mode": "ask"}, timeout=30)
print("/ask ->", r.status_code)
try:
    print(r.json())
except Exception as e:
    print("No JSON response", e)

# If processing started (202), poll progress
if r.status_code == 202:
    print("Processing started. Polling /video_progress...")
    for i in range(20):
        time.sleep(2)
        rp = s.post(base + "/video_progress", json={"video_url": video_url}, timeout=10)
        try:
            print(i, rp.status_code, rp.json())
        except Exception as e:
            print(i, rp.status_code, rp.text)
        if rp.status_code == 200:
            data = rp.json().get("data", {})
            prog = data.get("progress") if data else None
            if prog and prog.get("percent") == 100:
                print("Processing complete")
                break

print('Done')
