from google.adk.agents import Agent, LlmAgent
from gmail_tool import GmailTool
from google.adk.sessions import InMemorySessionService
from google.adk.runners import Runner
from google.genai import types # For creating message Content/Parts
from datetime import datetime
from dotenv import load_dotenv

import warnings
# Ignore all warnings
warnings.filterwarnings("ignore")

import logging
logging.basicConfig(level=logging.ERROR)

class FakeCredentials:
    account = "fake_account"
    client_id = None

class PokeAgent:
    def __init__(self, credentials, session_id):
        credentials = credentials
        gmail_tool = GmailTool(credentials)
        self.name = "PokeAgent"
        self.user_id = credentials.account
        self.session_id = session_id

        agent = Agent(
            name=self.name,
            model="gemini-2.5-flash-lite",
            description="A helpful assistant that can help with tasks related to working with your Google services",
            instruction="You are a helpful assistant that can help with tasks related to working with your Google services like Gmail, Drive, and Calendar",
            tools=[gmail_tool.fetch_gmail_messages, gmail_tool.fetch_gmail_messages_with_no_query],
        )

        self.session_service = InMemorySessionService()

        self._session = self.session_service.create_session_sync(
            app_name=self.name,
            user_id=self.user_id,
            session_id=self.session_id
        )

        self.runner = Runner(agent=agent, app_name=self.name, session_service=self.session_service)

    def run(self, query: str):
        content = types.Content(role='user', parts=[types.Part(text=query)])
        events = self.runner.run(user_id=self.user_id, session_id=self.session_id, new_message=content)

        resp = ""

        for event in events:
            # print(f"\nDEBUG EVENT: {event}\n")
            if event.is_final_response() and event.content:
                final_answer = event.content.parts[0].text.strip()
                print("\n🟢 FINAL ANSWER\n", final_answer, "\n")
                resp += final_answer
            
        return resp

if __name__ == "__main__":
    load_dotenv()
    credentials = FakeCredentials()
    agent = PokeAgent(credentials, "session_id")
    agent.run("Can you summarize my emails?")
