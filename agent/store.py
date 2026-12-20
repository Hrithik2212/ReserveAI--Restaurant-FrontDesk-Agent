"""In-memory booking store with hold expiry and double-booking protection.
State is process-local by design for the assignment; swap for Postgres/Redis in prod."""
import threading, time, uuid
from datetime import datetime
from .data import VENUES
HOLD_TTL_SECONDS=300
class BookingStore:
    def __init__(self,venues=None):
        self.venues={v["id"]:v for v in (venues or VENUES)}
        self.bookings={}; self._lock=threading.Lock()
    def _purge_expired(self):
        now=time.time()
        for b in self.bookings.values():
            if b["status"]=="held" and b["hold_expires_at"]<now: b["status"]="expired"
    def _seats_taken(self,venue_id,date,slot,exclude=None):
        self._purge_expired()
        return sum(b["party_size"] for b in self.bookings.values()
                   if b["venue_id"]==venue_id and b["date"]==date and b["slot"]==slot
                   and b["status"] in ("held","confirmed") and b["id"]!=exclude)
    def search_venues(self,area=None,cuisine=None,min_rating=None,max_cost=None,party_size=None,tag=None,limit=5):
        out=[]
        for v in self.venues.values():
            if area and area.lower() not in v["area"].lower(): continue
            if cuisine and not any(cuisine.lower() in c.lower() for c in v["cuisines"]): continue
            if min_rating and v["rating"]<min_rating: continue
            if max_cost and v["avg_cost_for_two"]>max_cost: continue
            if party_size and v["capacity"]<party_size: continue
            if tag and tag.lower() not in [t.lower() for t in v["tags"]]: continue
            out.append(v)
        out.sort(key=lambda v:(-v["rating"],v["avg_cost_for_two"]))
        return {"venues":out[:limit],"total_matched":len(out)}
    def check_availability(self,venue_id,date,slot,party_size):
        v=self.venues.get(venue_id)
        if not v: return {"error":f"Unknown venue {venue_id}"}
        if party_size<1: return {"error":"Party size must be at least 1"}
        if party_size>v["capacity"]: return {"available":False,"reason":f"Party of {party_size} exceeds venue capacity {v['capacity']}","suggestion":"Split across two tables or pick a larger venue"}
        taken=self._seats_taken(venue_id,date,slot); free=v["capacity"]-taken
        return {"available":free>=party_size,"venue":v["name"],"date":date,"slot":slot,"seats_free":free,"capacity":v["capacity"]}
    def hold_table(self,venue_id,date,slot,party_size,guest_name,phone=None):
        with self._lock:
            chk=self.check_availability(venue_id,date,slot,party_size)
            if chk.get("error") or not chk["available"]: return {"held":False,**chk}
            bid="BK-"+uuid.uuid4().hex[:8].upper()
            self.bookings[bid]={"id":bid,"venue_id":venue_id,"date":date,"slot":slot,"party_size":party_size,
              "guest_name":guest_name,"phone":phone,"status":"held","hold_expires_at":time.time()+HOLD_TTL_SECONDS,
              "created_at":datetime.now().isoformat(timespec="seconds")}
            return {"held":True,"booking_id":bid,"expires_in_seconds":HOLD_TTL_SECONDS,"venue":self.venues[venue_id]["name"],"date":date,"slot":slot,"party_size":party_size}
    def confirm_booking(self,booking_id):
        with self._lock:
            self._purge_expired(); b=self.bookings.get(booking_id)
            if not b: return {"confirmed":False,"error":"Booking not found"}
            if b["status"]=="expired": return {"confirmed":False,"error":"Hold expired; please hold again"}
            if b["status"]=="cancelled": return {"confirmed":False,"error":"Booking was cancelled"}
            b["status"]="confirmed"
            return {"confirmed":True,"booking_id":booking_id,"venue":self.venues[b["venue_id"]]["name"],"date":b["date"],"slot":b["slot"],"party_size":b["party_size"],"guest_name":b["guest_name"]}
    def modify_booking(self,booking_id,new_date=None,new_slot=None,new_party_size=None):
        with self._lock:
            self._purge_expired(); b=self.bookings.get(booking_id)
            if not b or b["status"] not in ("held","confirmed"): return {"modified":False,"error":"Active booking not found"}
            date=new_date or b["date"]; slot=new_slot or b["slot"]; size=new_party_size or b["party_size"]
            chk=self.check_availability(b["venue_id"],date,slot,size)
            # seats held by this booking itself should not block a same-slot resize check naively;
            # check_availability counts it, so adjust:
            if not chk.get("available") and (date,slot)==(b["date"],b["slot"]) and chk.get("seats_free",0)+b["party_size"]>=size:
                chk["available"]=True
            if chk.get("error") or not chk["available"]: return {"modified":False,**chk}
            b.update(date=date,slot=slot,party_size=size)
            return {"modified":True,"booking_id":booking_id,"date":date,"slot":slot,"party_size":size}
    def cancel_booking(self,booking_id):
        b=self.bookings.get(booking_id)
        if not b: return {"cancelled":False,"error":"Booking not found"}
        b["status"]="cancelled"; return {"cancelled":True,"booking_id":booking_id}
    def get_booking(self,booking_id):
        self._purge_expired(); return self.bookings.get(booking_id) or {"error":"Booking not found"}
