"""Deterministic generated dataset: 60 GoodFoods venues across Bengaluru."""
import random
AREAS=["Indiranagar","Koramangala","HSR Layout","Whitefield","JP Nagar","MG Road","Hebbal","Bellandur","Sarjapur Road","Malleshwaram","Frazer Town","Electronic City"]
CUISINES=[["North Indian","Mughlai"],["South Indian"],["Italian","Continental"],["Pan-Asian","Thai"],["Mexican"],["Biryani","Hyderabadi"],["Cafe","Continental"],["Japanese","Sushi"],["Mediterranean"],["Bengali"],["Kerala"],["Fast Food","Burgers"]]
NAMES=["Spice Route","Olive Grove","Basil & Bean","Saffron Table","Coastal Catch","Urban Tadka","The Courtyard","Noodle Theory","Ember Kitchen","Lotus Leaf"]
def generate_venues(n=60,seed=42):
    rng=random.Random(seed); venues=[]
    for i in range(n):
        area=AREAS[i%len(AREAS)]; cuisine=CUISINES[(i*5+2)%len(CUISINES)]
        venues.append({"id":f"GF{i+1:03d}","name":f"{NAMES[i%len(NAMES)]} {area}","area":area,"cuisines":cuisine,
        "capacity":rng.choice([24,32,40,48,60,80,100]),"avg_cost_for_two":rng.choice([600,800,1000,1200,1500,1800,2200]),
        "rating":round(rng.uniform(3.8,4.9),1),"veg_friendly":rng.random()<0.7,"outdoor":rng.random()<0.4,
        "parking":rng.random()<0.6,"wheelchair_accessible":rng.random()<0.75,"open_hours":"11:00-23:00",
        "tags":rng.sample(["family","date-night","groups","quiet","live-music","rooftop","pet-friendly","work-friendly"],k=3)})
    return venues
VENUES=generate_venues()
