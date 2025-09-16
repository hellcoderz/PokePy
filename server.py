from fastapi import FastAPI, Request, HTTPException, Depends, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import google.generativeai as genai
import google.auth
from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
import os
import json
import uuid
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
import uvicorn
from dotenv import load_dotenv
from pydantic_ai import Agent
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.providers.google import GoogleProvider
import base64
import email
from bs4 import BeautifulSoup
from poke_agent import PokeAgent

load_dotenv()

# Configuration
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = os.getenv("GOOGLE_CLIENT_SECRET")
GOOGLE_REDIRECT_URI = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:8000/auth/callback")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

MAIN_MODEL_NAME = "gemini-2.5-flash"
LITE_MODEL_NAME = "gemini-2.5-flash-lite"

if not GEMINI_API_KEY:
    raise ValueError("GEMINI_API_KEY is not set")

provider = GoogleProvider(api_key=GEMINI_API_KEY)
model = GoogleModel(LITE_MODEL_NAME, provider=provider)
agent = Agent(model, system_prompt="You are PokePy, an AI productivity assistant with access to the user's Google services (Gmail, Drive, Calendar).")

app = FastAPI(title="PokePy Agent", description="AI-powered productivity assistant")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Templates and static files
templates = Jinja2Templates(directory="templates")

# OAuth scopes
SCOPES = [
    'https://www.googleapis.com/auth/userinfo.email',
    'https://www.googleapis.com/auth/userinfo.profile',
    'https://www.googleapis.com/auth/gmail.readonly',
    'https://www.googleapis.com/auth/drive.readonly',
    'https://www.googleapis.com/auth/calendar.readonly',
    'openid'
]

# In-memory session storage (use Redis in production)
sessions: Dict[str, Dict[str, Any]] = {}
user_credentials: Dict[str, Credentials] = {}

# Pydantic models
class ChatMessage(BaseModel):
    message: str
    session_id: Optional[str] = None

class ChatResponse(BaseModel):
    response: str
    session_id: str

class APIChatRequest(BaseModel):
    message: str
    session_id: str

class APIChatResponse(BaseModel):
    response: str
    session_id: str

# Utility functions
def get_or_create_session(session_id: Optional[str] = None) -> str:
    """Get existing session or create new one"""
    if not session_id or session_id not in sessions:
        session_id = str(uuid.uuid4())
        sessions[session_id] = {
            "created_at": datetime.now(),
            "messages": [],
            "user_id": None
        }
    return session_id

def get_google_flow():
    """Create Google OAuth flow"""
    return Flow.from_client_config(
        {
            "web": {
                "client_id": GOOGLE_CLIENT_ID,
                "client_secret": GOOGLE_CLIENT_SECRET,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": [GOOGLE_REDIRECT_URI]
            }
        },
        scopes=SCOPES,
        redirect_uri=GOOGLE_REDIRECT_URI
    )

def get_gemini_model():
    """Initialize Gemini model"""
    if not GEMINI_API_KEY:
        raise HTTPException(status_code=500, detail="Gemini API key not configured")
    
    genai.configure(api_key=GEMINI_API_KEY)
    return genai.GenerativeModel(MAIN_MODEL_NAME)

def extract_email_body(payload):
    """Extract text content from Gmail message payload"""
    body = ""
    
    def extract_from_part(part):
        nonlocal body
        if part.get('mimeType') == 'text/plain':
            data = part.get('body', {}).get('data')
            if data:
                try:
                    decoded_data = base64.urlsafe_b64decode(data).decode('utf-8')
                    body += decoded_data + "\n"
                except:
                    pass
        elif part.get('mimeType') == 'text/html':
            data = part.get('body', {}).get('data')
            if data:
                try:
                    decoded_data = base64.urlsafe_b64decode(data).decode('utf-8')
                    # Convert HTML to text using BeautifulSoup
                    soup = BeautifulSoup(decoded_data, 'html.parser')
                    body += soup.get_text() + "\n"
                except:
                    pass
        elif part.get('mimeType') == 'multipart/alternative' or part.get('mimeType') == 'multipart/mixed':
            # Handle multipart messages
            for subpart in part.get('parts', []):
                extract_from_part(subpart)
    
    # Handle single part messages
    if payload.get('mimeType') == 'text/plain':
        data = payload.get('body', {}).get('data')
        if data:
            try:
                decoded_data = base64.urlsafe_b64decode(data).decode('utf-8')
                body = decoded_data
            except:
                body = "Could not decode message body"
    elif payload.get('mimeType') == 'text/html':
        data = payload.get('body', {}).get('data')
        if data:
            try:
                decoded_data = base64.urlsafe_b64decode(data).decode('utf-8')
                soup = BeautifulSoup(decoded_data, 'html.parser')
                body = soup.get_text()
            except:
                body = "Could not decode message body"
    elif payload.get('mimeType') == 'multipart/alternative' or payload.get('mimeType') == 'multipart/mixed':
        # Handle multipart messages
        for part in payload.get('parts', []):
            extract_from_part(part)
    
    # Clean up the body text
    if body:
        # Remove excessive whitespace
        body = ' '.join(body.split())
        # Limit length to avoid too much context
        if len(body) > 1000:
            body = body[:1000] + "..."
    
    return body if body else "No body content available"

# Routes
@app.get("/", response_class=HTMLResponse)
async def root(request: Request):
    """Root endpoint - redirect to integration page"""
    return RedirectResponse(url="/integration")

@app.get("/integration", response_class=HTMLResponse)
async def integration_page(request: Request):
    """Integration page with app setup options"""
    return templates.TemplateResponse("integration.html", {
        "request": request,
        "google_client_id": GOOGLE_CLIENT_ID
    })

@app.get("/auth/google")
async def google_auth():
    """Initiate Google OAuth flow"""
    if not GOOGLE_CLIENT_ID or not GOOGLE_CLIENT_SECRET:
        raise HTTPException(status_code=500, detail="Google OAuth not configured")
    
    flow = get_google_flow()
    authorization_url, state = flow.authorization_url(
        access_type='offline',
        include_granted_scopes='true'
    )
    
    # Store state for verification
    session_id = get_or_create_session()
    sessions[session_id]["oauth_state"] = state
    
    return RedirectResponse(url=authorization_url)

@app.get("/auth/callback")
async def google_callback(request: Request, code: str = None, state: str = None):
    """Handle Google OAuth callback"""
    if not code:
        raise HTTPException(status_code=400, detail="Authorization code not provided")
    
    # Find session by state
    session_id = None
    for sid, session in sessions.items():
        if session.get("oauth_state") == state:
            session_id = sid
            break
    
    if not session_id:
        raise HTTPException(status_code=400, detail="Invalid state parameter")
    
    try:
        flow = get_google_flow()
        flow.fetch_token(code=code)
        
        credentials = flow.credentials
        user_credentials[session_id] = credentials
        
        # Update session
        sessions[session_id]["user_id"] = str(uuid.uuid4())
        sessions[session_id]["authenticated"] = True
        sessions[session_id]["credentials"] = {
            "token": credentials.token,
            "refresh_token": credentials.refresh_token,
            "expiry": credentials.expiry.isoformat() if credentials.expiry else None
        }
        
        # Set session cookie and redirect to chat
        response = RedirectResponse(url="/chat")
        response.set_cookie(key="session_id", value=session_id, httponly=True, secure=False, samesite="lax")
        return response
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"OAuth error: {str(e)}")

@app.get("/chat", response_class=HTMLResponse)
async def chat_page(request: Request):
    """Chat interface page"""
    return templates.TemplateResponse("chat.html", {"request": request})

@app.post("/api/chat/agent", response_model=APIChatResponse)
async def api_chat_agent(request: Request):
    """API endpoint for chat using Google session/cookies"""
    # Get session from cookies or headers
    session_id = request.cookies.get("session_id")
    
    if not session_id or session_id not in sessions:
        raise HTTPException(status_code=401, detail="No valid Google session found")
    
    session = sessions[session_id]
    if not session.get("authenticated"):
        raise HTTPException(status_code=401, detail="Not authenticated with Google")
    
    # Get user credentials from Google OAuth
    if session_id not in user_credentials:
        raise HTTPException(status_code=401, detail="Google credentials not found")
    
    credentials = user_credentials[session_id]
    
    # Get message from request body
    try:
        body = await request.json()
        message = body.get("message", "")
    except:
        raise HTTPException(status_code=400, detail="Invalid request body")
    
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")
    
    try:
        poke_agent = PokeAgent(credentials, session_id)
        print(f"Running agent with message: {message}")
        response_text = poke_agent.run(message)
        
        return APIChatResponse(response=response_text, session_id=session_id)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating response: {str(e)}")

@app.post("/api/chat/google", response_model=APIChatResponse)
async def api_chat_google(request: Request):
    """API endpoint for chat using Google session/cookies"""
    # Get session from cookies or headers
    session_id = request.cookies.get("session_id")
    
    if not session_id or session_id not in sessions:
        raise HTTPException(status_code=401, detail="No valid Google session found")
    
    session = sessions[session_id]
    if not session.get("authenticated"):
        raise HTTPException(status_code=401, detail="Not authenticated with Google")
    
    # Get user credentials from Google OAuth
    if session_id not in user_credentials:
        raise HTTPException(status_code=401, detail="Google credentials not found")
    
    credentials = user_credentials[session_id]
    
    # Get message from request body
    try:
        body = await request.json()
        message = body.get("message", "")
    except:
        raise HTTPException(status_code=400, detail="Invalid request body")
    
    if not message:
        raise HTTPException(status_code=400, detail="Message is required")
    
    try:
        # Get Gemini model
        # model = get_gemini_model()
        
        # Add user message to session
        session["messages"].append({"role": "user", "content": message})
        
        # Prepare context from user's Google services using their credentials
        context = ""
        try:
            # Get Gmail context
            gmail_service = build('gmail', 'v1', credentials=credentials)
            messages = gmail_service.users().messages().list(userId='me', maxResults=5).execute()
            if messages.get('messages'):
                context += "Recent Gmail messages available for context:\n"
                gmail_messages = messages.get('messages')
                for message in gmail_messages:
                    try:
                        # Get message details with full content
                        msg_details = gmail_service.users().messages().get(
                            userId='me', 
                            id=message['id'], 
                            format='full'
                        ).execute()
                        
                        # Extract headers
                        headers = msg_details['payload'].get('headers', [])
                        subject = next((h['value'] for h in headers if h['name'] == 'Subject'), 'No subject')
                        sender = next((h['value'] for h in headers if h['name'] == 'From'), 'No sender')
                        recipient = next((h['value'] for h in headers if h['name'] == 'To'), 'No recipient')
                        date = next((h['value'] for h in headers if h['name'] == 'Date'), 'No date')
                        
                        # Extract body content
                        body_text = extract_email_body(msg_details['payload'])
                        
                        context += f"Subject: {subject}\n"
                        context += f"From: {sender}\n"
                        context += f"To: {recipient}\n"
                        context += f"Date: {date}\n"
                        context += f"Body: {body_text}\n"
                        context += f"--------------------------------\n"
                        
                    except Exception as e:
                        context += f"Error processing message {message['id']}: {str(e)}\n"
                        context += f"--------------------------------\n"
            
            # Get Drive context
            drive_service = build('drive', 'v3', credentials=credentials)
            files = drive_service.files().list(pageSize=5).execute()
            if files.get('files'):
                context += "Recent Google Drive files available for context.\n"
            
            # Get Calendar context
            calendar_service = build('calendar', 'v3', credentials=credentials)
            events = calendar_service.events().list(calendarId='primary', maxResults=5).execute()
            if events.get('items'):
                context += "Recent calendar events available for context.\n"
                
        except Exception as e:
            context += f"Note: Some Google services may not be accessible: {str(e)}\n"
        
        # Prepare conversation history
        conversation_history = ""
        for msg in session["messages"][-10:]:  # Last 10 messages
            role = "Human" if msg["role"] == "user" else "Assistant"
            conversation_history += f"{role}: {msg['content']}\n"
        
        # Create prompt
        prompt = f"""You are PokePy, an AI productivity assistant with access to the user's Google services (Gmail, Drive, Calendar).

Context from user's Google services:
{context}

Conversation history:
{conversation_history}

Current user message: {message}

Please provide a helpful response. You can reference the user's Google services context when relevant."""

        # Generate response
        # response = model.generate_content(prompt)
        # response_text = response.text

        print(prompt)

        response = await agent.run(prompt)
        response_text = response.output
        
        # Add assistant response to session
        session["messages"].append({"role": "assistant", "content": response_text})
        
        return APIChatResponse(response=response_text, session_id=session_id)
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating response: {str(e)}")

@app.get("/api/session/new")
async def create_session():
    """Create a new session"""
    session_id = get_or_create_session()
    return {"session_id": session_id}

@app.get("/api/session/{session_id}/status")
async def get_session_status(session_id: str):
    """Get session status"""
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    
    session = sessions[session_id]
    return {
        "session_id": session_id,
        "authenticated": session.get("authenticated", False),
        "created_at": session["created_at"],
        "message_count": len(session["messages"])
    }

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
