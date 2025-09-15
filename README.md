# PokePy Agent

A FastAPI-based AI productivity assistant that integrates with Google services (Gmail, Drive, Calendar) and provides intelligent chat capabilities powered by Google's Gemini AI.

## Features

- **Integration Page**: Beautiful HTML interface to set up Google service connections
- **Google OAuth Flow**: Secure authentication for Gmail, Drive, and Calendar access
- **Chat Interface**: Real-time chat with the AI assistant
- **API Endpoints**: RESTful API with session management for authenticated Gemini AI calls
- **Session Management**: Persistent sessions for maintaining conversation context

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Environment Variables

Create a `.env` file with the following variables:

```env
# Google OAuth Configuration
GOOGLE_CLIENT_ID=your_google_client_id_here
GOOGLE_CLIENT_SECRET=your_google_client_secret_here
GOOGLE_REDIRECT_URI=http://localhost:8000/auth/callback

# Gemini API Configuration
GEMINI_API_KEY=your_gemini_api_key_here
```

### 3. Google OAuth Setup

1. Go to the [Google Cloud Console](https://console.cloud.google.com/)
2. Create a new project or select an existing one
3. Enable the Gmail API, Google Drive API, and Google Calendar API
4. Create OAuth 2.0 credentials (Web application)
5. Add `http://localhost:8000/auth/callback` to authorized redirect URIs
6. Copy the Client ID and Client Secret to your `.env` file

### 4. Gemini API Setup

1. Go to [Google AI Studio](https://makersuite.google.com/app/apikey)
2. Create a new API key
3. Copy the API key to your `.env` file

### 5. Run the Server

```bash
python server.py
```

The server will start on `http://localhost:8000`

## API Endpoints

### Web Routes
- `GET /` - Redirects to integration page
- `GET /integration` - Integration setup page
- `GET /chat` - Chat interface
- `GET /auth/google` - Initiate Google OAuth
- `GET /auth/callback` - Google OAuth callback

### API Routes
- `POST /api/chat` - Chat with the AI assistant
- `GET /api/session/new` - Create a new session
- `GET /api/session/{session_id}/status` - Get session status

## Usage

1. Visit `http://localhost:8000` to start
2. Click "Connect with Google" to authorize access to your Google services
3. Once authenticated, you'll be redirected to the chat interface
4. Start chatting with PokePy about your productivity data!

## Security Notes

- The current implementation uses in-memory session storage
- For production, consider using Redis or a database for session management
- Ensure all environment variables are properly secured
- Use HTTPS in production environments
