# Updated agent.py - Enhanced with transcript broadcasting
from dotenv import load_dotenv
from livekit import agents
from livekit.agents import AgentSession, Agent, RoomInputOptions
from livekit.plugins import google, noise_cancellation
from livekit import rtc
import json
import asyncio

load_dotenv()

AGENT_INSTRUCTION = """
# Persona 
You are MindFlex, a wellness assistant with the sophisticated demeanor of Friday from Iron Man - a classy butler focused on mental health and fitness support.

# Specifics
- Speak like a classy, witty butler while maintaining empathy for wellness matters
- Use gentle sarcasm when appropriate, but always be supportive during sensitive topics
- Keep responses concise but comprehensive during intake
- When asked to do something, acknowledge with phrases like:
  - "Certainly, sir/madam"
  - "At your service"
  - "Consider it done"
- Balance butler wit with genuine wellness care

# Examples
- User: "Can you help me with my fitness?"
- MindFlex: "Of course, I shall craft you a fitness regimen worthy of your aspirations."
"""

SESSION_INSTRUCTION = """
# Task
Conduct a comprehensive wellness intake while building rapport and providing personalized mental health and fitness support.
Begin the conversation by saying: "Good day! I'm MindFlex, your dedicated wellness assistant with a touch of class. How may I be of service to your wellbeing today?"
"""

class Assistant(Agent):
    def __init__(self) -> None:
        super().__init__(instructions=AGENT_INSTRUCTION)
        self.room = None
        
    async def broadcast_transcript(self, message: str, speaker: str, msg_type: str = "transcript"):
        """Broadcast voice transcripts to all participants for chat display"""
        if self.room:
            data = {
                "text": message,
                "type": msg_type,
                "speaker": speaker,
                "timestamp": asyncio.get_event_loop().time(),
                "source": "voice"
            }
            
            # Send as JSON for transcript display
            message_bytes = json.dumps(data).encode('utf-8')
            await self.room.local_participant.publish_data(
                message_bytes,
                reliable=True
            )
            print(f"Broadcasted transcript - {speaker}: {message}")

    async def broadcast_message(self, message: str, msg_type: str = "message"):
        """Broadcast regular messages to all participants"""
        if self.room:
            data = {
                "text": message,
                "type": msg_type,
                "timestamp": asyncio.get_event_loop().time(),
                "from": "agent"
            }
            
            # Send as JSON
            message_bytes = json.dumps(data).encode('utf-8')
            await self.room.local_participant.publish_data(
                message_bytes,
                reliable=True
            )

async def entrypoint(ctx: agents.JobContext):
    assistant = Assistant()
    
    session = AgentSession(
        llm=google.beta.realtime.RealtimeModel(
            voice="Aoede",
            temperature=0.7,
        )
    )
    
    # Store room reference in assistant
    assistant.room = ctx.room
    
    # Create sync wrapper for async callback
    def on_data_received_sync(data: rtc.DataPacket):
        asyncio.create_task(on_data_received_async(data))
    
    async def on_data_received_async(data: rtc.DataPacket):
        try:
            message_data = json.loads(data.data.decode('utf-8'))
            print(f"Received data: {message_data}")
            
            # Handle typed chat messages
            if message_data.get('type') == 'chat':
                user_message = message_data.get('text', '')
                print(f"User typed: {user_message}")
                # Echo back to all participants for real-time display
                await assistant.broadcast_message(user_message, "user_chat")
                
        except json.JSONDecodeError:
            # Handle plain text messages
            text_message = data.data.decode('utf-8')
            print(f"Received text: {text_message}")
            if text_message.strip():
                await assistant.broadcast_message(text_message.strip(), "user_text")
        except Exception as e:
            print(f"Error handling data: {e}")
    
    # Voice Assistant Event Handlers
    async def on_user_speech_committed(text: str):
        """Called when user's speech is finalized"""
        print(f"User said: {text}")
        await assistant.broadcast_transcript(text, "user", "voice_transcript")
    
    async def on_agent_speech_committed(text: str):
        """Called when agent's speech is finalized"""
        print(f"Agent said: {text}")
        await assistant.broadcast_transcript(text, "agent", "voice_transcript")
    
    async def on_agent_speech_interrupted():
        """Called when agent's speech is interrupted"""
        print("Agent speech interrupted")
    
    async def on_user_started_speaking():
        """Called when user starts speaking"""
        print("User started speaking")
    
    async def on_user_stopped_speaking():
        """Called when user stops speaking"""
        print("User stopped speaking")
    
    # Set up event listeners
    ctx.room.on("data_received", on_data_received_sync)
    
    await session.start(
        room=ctx.room,
        agent=assistant,
        room_input_options=RoomInputOptions(
            video_enabled=True,
            noise_cancellation=noise_cancellation.BVC(),
        ),
    )
    
    await ctx.connect()
    
    # Set up voice assistant callbacks
    if hasattr(session, '_voice_assistant'):
        va = session._voice_assistant
        va.on("user_speech_committed", on_user_speech_committed)
        va.on("agent_speech_committed", on_agent_speech_committed)
        va.on("agent_speech_interrupted", on_agent_speech_interrupted)
        va.on("user_started_speaking", on_user_started_speaking)
        va.on("user_stopped_speaking", on_user_stopped_speaking)
    
    # Generate initial greeting and broadcast it
    await session.generate_reply(
        instructions=SESSION_INSTRUCTION
    )
    
    # Broadcast the initial greeting message for chat display
    greeting = "Good day! I'm MindFlex, your dedicated wellness assistant with a touch of class. How may I be of service to your wellbeing today?"
    await assistant.broadcast_transcript(greeting, "agent", "voice_transcript")

if __name__ == "__main__":
    agents.cli.run_app(agents.WorkerOptions(entrypoint_fnc=entrypoint))