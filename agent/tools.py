"""Tool schemas (OpenAI/Groq-compatible function calling) + dispatcher.
MCP-style: each tool is a named, schema-described capability the LLM may invoke;
the dispatcher is the only path from model output to side effects, and it validates."""
import json
TOOL_SCHEMAS=[
 {"type":"function","function":{"name":"search_venues","description":"Search/recommend GoodFoods venues by area, cuisine, rating, budget, party size or vibe tag.","parameters":{"type":"object","properties":{"area":{"type":"string"},"cuisine":{"type":"string"},"min_rating":{"type":"number"},"max_cost":{"type":"integer","description":"Max avg cost for two in INR"},"party_size":{"type":"integer"},"tag":{"type":"string","description":"e.g. date-night, family, rooftop, quiet"},"limit":{"type":"integer"}},"required":[]}}},
 {"type":"function","function":{"name":"check_availability","description":"Check if a venue can seat a party on a date at a slot (HH:MM, 11:00-22:30).","parameters":{"type":"object","properties":{"venue_id":{"type":"string"},"date":{"type":"string","description":"YYYY-MM-DD"},"slot":{"type":"string"},"party_size":{"type":"integer"}},"required":["venue_id","date","slot","party_size"]}}},
 {"type":"function","function":{"name":"hold_table","description":"Hold a table for 5 minutes while the guest confirms details.","parameters":{"type":"object","properties":{"venue_id":{"type":"string"},"date":{"type":"string"},"slot":{"type":"string"},"party_size":{"type":"integer"},"guest_name":{"type":"string"},"phone":{"type":"string"}},"required":["venue_id","date","slot","party_size","guest_name"]}}},
 {"type":"function","function":{"name":"confirm_booking","description":"Confirm a held booking by booking_id.","parameters":{"type":"object","properties":{"booking_id":{"type":"string"}},"required":["booking_id"]}}},
 {"type":"function","function":{"name":"modify_booking","description":"Change date, slot and/or party size of an active booking.","parameters":{"type":"object","properties":{"booking_id":{"type":"string"},"new_date":{"type":"string"},"new_slot":{"type":"string"},"new_party_size":{"type":"integer"}},"required":["booking_id"]}}},
 {"type":"function","function":{"name":"cancel_booking","description":"Cancel a booking by booking_id.","parameters":{"type":"object","properties":{"booking_id":{"type":"string"}},"required":["booking_id"]}}},
]
def dispatch(store,name,args):
    fn=getattr(store,name,None)
    if fn is None or name.startswith("_"): return {"error":f"Unknown tool {name}"}
    try: return fn(**args)
    except TypeError as e: return {"error":f"Bad arguments for {name}: {e}"}
