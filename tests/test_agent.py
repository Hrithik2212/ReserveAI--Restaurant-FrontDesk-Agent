import sys, pathlib
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from agent.store import BookingStore
from agent.agent import ReservationAgent
from agent.llm import MockLLM
from agent.data import VENUES
def test_dataset(): assert len(VENUES)==60 and len({v["id"] for v in VENUES})==60
def test_search_filters():
    s=BookingStore(); r=s.search_venues(area="Indiranagar",limit=10)
    assert r["venues"] and all("Indiranagar" in v["area"] for v in r["venues"])
def test_hold_confirm_cancel():
    s=BookingStore(); v=VENUES[0]
    h=s.hold_table(v["id"],"2026-12-20","20:00",4,"Hrithik"); assert h["held"]
    c=s.confirm_booking(h["booking_id"]); assert c["confirmed"]
    assert s.cancel_booking(h["booking_id"])["cancelled"]
def test_double_booking_blocked():
    s=BookingStore(); v=min(VENUES,key=lambda x:x["capacity"])
    h=s.hold_table(v["id"],"2026-12-20","20:00",v["capacity"],"A"); assert h["held"]
    h2=s.hold_table(v["id"],"2026-12-20","20:00",2,"B"); assert not h2["held"]
def test_party_overflow():
    s=BookingStore(); v=VENUES[0]
    r=s.check_availability(v["id"],"2026-12-20","20:00",v["capacity"]+50)
    assert not r["available"] and "capacity" in r["reason"]
def test_modify_and_unknown():
    s=BookingStore(); v=VENUES[0]
    h=s.hold_table(v["id"],"2026-12-20","20:00",2,"A")
    assert s.modify_booking(h["booking_id"],new_slot="21:00")["modified"]
    assert not s.confirm_booking("BK-NOPE")["confirmed"]
def test_agent_mock_loop():
    a=ReservationAgent(client=MockLLM())
    # mock always tool-calls; loop must terminate via MAX_STEPS, not hang
    out=a.chat("book a table for 4"); assert isinstance(out,str) and a.trace
if __name__=="__main__":
    for name,fn in sorted(globals().items()):
        if name.startswith("test_"): fn(); print("PASS",name)
