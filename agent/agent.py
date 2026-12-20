"""Reservation agent: from-scratch tool-calling loop (no LangChain).
LLM decides intent and which tools to call; we execute, feed results back, repeat
until the model answers in text or MAX_STEPS is hit. Guardrails: tool allowlist,
argument validation in the store, step cap, and a system prompt that forbids
inventing venues/prices/availability."""
import json
from datetime import date
from .store import BookingStore
from .tools import TOOL_SCHEMAS, dispatch
from .llm import get_client
MAX_STEPS=6
SYSTEM_PROMPT="""You are GoodFoods' reservation assistant for 60 Bengaluru venues.
Rules:
- Use tools for every factual claim (venues, prices, availability, bookings). Never invent a venue, price, slot or booking id.
- Recommend at most 3 venues, with area, cuisine, rating and cost for two.
- Before holding, collect: venue, date (YYYY-MM-DD; today is {today}), slot, party size, guest name. Ask one clarifying question if something essential is missing or ambiguous (e.g. 'tomorrow evening' -> propose a concrete slot and confirm).
- Always hold_table before confirm_booking, and read back venue/date/slot/party size for explicit confirmation.
- If a tool returns unavailable/error, explain plainly and offer the nearest alternative (different slot, area or venue).
- Party sizes above venue capacity: suggest a larger venue or split tables; never promise seating the tool did not grant.
- Keep replies short and warm. Currency is INR."""
class ReservationAgent:
    def __init__(self,store=None,client=None):
        self.store=store or BookingStore(); self.client=client or get_client()
        self.messages=[{"role":"system","content":SYSTEM_PROMPT.format(today=date.today().isoformat())}]
        self.trace=[]
    def chat(self,user_text):
        self.messages.append({"role":"user","content":user_text})
        for _ in range(MAX_STEPS):
            msg=self.client.chat(self.messages,TOOL_SCHEMAS)
            calls=msg.get("tool_calls") or []
            if not calls:
                text=msg.get("content") or "Sorry, I could not complete that. Could you rephrase?"
                self.messages.append({"role":"assistant","content":text}); return text
            self.messages.append({"role":"assistant","content":msg.get("content"),"tool_calls":calls})
            for c in calls:
                name=c["function"]["name"]
                try: args=json.loads(c["function"]["arguments"] or "{}")
                except json.JSONDecodeError: args={}
                result=dispatch(self.store,name,args)
                self.trace.append({"tool":name,"args":args,"result":result})
                self.messages.append({"role":"tool","tool_call_id":c.get("id","call"),"name":name,"content":json.dumps(result)})
        return "I need a moment with that one - could you confirm the venue, date, time and party size?"
