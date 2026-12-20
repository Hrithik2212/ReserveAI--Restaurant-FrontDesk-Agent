"""Streamlit frontend: chat + venue explorer + my bookings + tool trace (debug)."""
import streamlit as st
from agent.agent import ReservationAgent
from agent.data import VENUES
st.set_page_config(page_title="GoodFoods Reservations",page_icon="🍽️",layout="wide")
if "agent" not in st.session_state:
    st.session_state.agent=ReservationAgent(); st.session_state.history=[]
agent=st.session_state.agent
st.title("🍽️ GoodFoods - Reservation Assistant")
if getattr(agent.client,"available",False):
    mode=f"Live LLM ({getattr(agent.client,'provider_name','api')} · {getattr(agent.client,'model','')})"
else:
    mode="Offline mock (set LLM_API_KEY, OPENROUTER_API_KEY, or GEMINI_API_KEY for live model)"
st.caption(f"60 venues across Bengaluru · {mode}")
left,right=st.columns([3,2])
with left:
    for role,text in st.session_state.history:
        with st.chat_message(role): st.write(text)
    if prompt:=st.chat_input("e.g. Italian place in Indiranagar for 4 tomorrow 8pm"):
        st.session_state.history.append(("user",prompt))
        reply=agent.chat(prompt)
        st.session_state.history.append(("assistant",reply)); st.rerun()
with right:
    st.subheader("Venues")
    area=st.selectbox("Area",["All"]+sorted({v["area"] for v in VENUES}))
    rows=[v for v in VENUES if area=="All" or v["area"]==area]
    st.dataframe([{ "ID":v["id"],"Venue":v["name"],"Cuisine":", ".join(v["cuisines"]),"Rating":v["rating"],"Cost for two":v["avg_cost_for_two"],"Capacity":v["capacity"]} for v in rows],hide_index=True)
    st.subheader("My bookings")
    bookings=list(agent.store.bookings.values())
    st.write(bookings if bookings else "No bookings yet in this session.")
    with st.expander("Tool-call trace (debug)"): st.json(agent.trace)
