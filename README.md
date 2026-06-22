# AI-Powered YouTube Chatbot using RAG with Authentication and Chat History

 (Flask + MongoDB + HTML/CSS/JS) with:
- Signup/Login authentication
- User dashboard with stats
- YouTube RAG chatbot
- Chat history persistence per user

## Project Structure

- backend/ -> Flask backend (routes, models, controllers, middleware)
- frontend/ -> reserved optional frontend tooling folder
- templates/ -> HTML pages
- static/ -> CSS and JavaScript
- run.py -> app entry point

## Prerequisites

1. Python 3.10+
2. MongoDB running locally (or update MONGO_URI)
3. Ollama running locally with models:
   - llama2
   - nomic-embed-text

## Setup

1. Create and activate virtual environment
2. Install dependencies:

   pip install -r requirements.txt

3. Copy env file:

   copy .env.example .env

4. Update .env values if needed

5. Start Flask app:

   python run.py

6. Open browser:

   http://127.0.0.1:5000

## API Endpoints

- POST /signup
- POST /login
- POST /logout
- POST /ask
- GET /history
- GET /dashboard/stats
- GET /health

## Usage Flow

1. Signup on home page
2. Login and open dashboard
3. Go to Chat page
4. Paste YouTube URL and ask question
5. Use optional buttons:
   - Summarize Video
   - Extract Key Points
6. Open History page to view previous chats

## Notes

- Authentication uses Flask session-based login (beginner-friendly).
- History is automatically filtered by logged-in user.
- RAG pipeline integration is adapted from existing main.py logic.
- If Ollama is not running, /ask will return an error message.
- After code changes, fully stop old run.py processes and start one fresh server instance.

## Viva Explanation (Short)

- Frontend: Flask templates + static JavaScript sends requests to Flask REST endpoints.
- Backend: Auth, dashboard, chat, and history routes call controller layer.
- Database: MongoDB stores users and chat history.
- AI: On ask, transcript is loaded, chunked, embedded, retrieved, and answered with LLM.
