import base64
from bs4 import BeautifulSoup
from googleapiclient.discovery import build

class GmailMessage:
    def __init__(self, subject, sender, recipient, date, body):
        self.subject = subject
        self.from_ = sender
        self.to = recipient
        self.date = date
        self.body = body
    
    def to_string(self):
        return f"Subject: {self.subject}\nFrom: {self.from_}\nTo: {self.to}\nDate: {self.date}\nBody: {self.body}"

class GmailTool:
    def __init__(self, credentials):
        self.credentials = credentials

    def extract_from_part(self, body, part):
        if part.get("mimeType") == "text/plain":
            data = part.get("body", {}).get("data")
            if data:
                try:
                    decoded_data = base64.urlsafe_b64decode(data).decode("utf-8")
                    body += decoded_data + "\n"
                except:
                    pass
        elif part.get("mimeType") == "text/html":
            data = part.get("body", {}).get("data")
            if data:
                try:
                    decoded_data = base64.urlsafe_b64decode(data).decode("utf-8")
                    # Convert HTML to text using BeautifulSoup
                    soup = BeautifulSoup(decoded_data, "html.parser")
                    body += soup.get_text() + "\n"
                except:
                    pass
        elif (
            part.get("mimeType") == "multipart/alternative"
            or part.get("mimeType") == "multipart/mixed"
        ):
            # Handle multipart messages
            for subpart in part.get("parts", []):
                self.extract_from_part(body, subpart)

    def extract_email_body(self, payload):
        """Extract text content from Gmail message payload"""
        body = ""

        # Handle single part messages
        if payload.get("mimeType") == "text/plain":
            data = payload.get("body", {}).get("data")
            if data:
                try:
                    decoded_data = base64.urlsafe_b64decode(data).decode("utf-8")
                    body = decoded_data
                except:
                    body = "Could not decode message body"
        elif payload.get("mimeType") == "text/html":
            data = payload.get("body", {}).get("data")
            if data:
                try:
                    decoded_data = base64.urlsafe_b64decode(data).decode("utf-8")
                    soup = BeautifulSoup(decoded_data, "html.parser")
                    body = soup.get_text()
                except:
                    body = "Could not decode message body"
        elif (
            payload.get("mimeType") == "multipart/alternative"
            or payload.get("mimeType") == "multipart/mixed"
        ):
            # Handle multipart messages
            for part in payload.get("parts", []):
                self.extract_from_part(body, part)

        # Clean up the body text
        if body:
            # Remove excessive whitespace
            body = " ".join(body.split())
            # Limit length to avoid too much context
            if len(body) > 1000:
                body = body[:1000] + "..."

        return body if body else "No body content available"

    def fetch_gmail_messages_with_no_query(self):
        """Fetch Gmail messages from the user's inbox without a query.
        Returns:
            str: List of Fetched Emails.
        """
        return self.fetch_gmail_messages(query="")

    def fetch_gmail_messages(self, query: str = ""):
        """Fetch Gmail messages from the user's inbox.
        Args:
            query (str): The query to search for in the messages (use it if you can extrac a query from the user's message).
        Returns:
            str: List of Fetched Emails.
        """
        if self.credentials.client_id is None:
            return [GmailMessage(subject="No credentials", sender="No sender", recipient="No recipient", date="No date", body="No body")]

        maxResults = 100

        print(f"Fetching Gmail messages with query: {query} and maxResults: {maxResults}")
        _messages = []
        gmail_service = build('gmail', 'v1', credentials=self.credentials)
        messages = gmail_service.users().messages().list(userId='me', maxResults=maxResults).execute()
        if messages.get('messages'):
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
                    body_text = self.extract_email_body(msg_details['payload'])
                    
                    _messages.append(GmailMessage(subject, sender, recipient, date, body_text).to_string())
                    
                except Exception as e:
                    print(f"Error processing message {message['id']}: {str(e)}")

        return "Emails:\n" + "\n------------------------------------------------------\n".join(_messages)
