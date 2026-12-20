"""Build complete, faithfully transcribed data/brikoven/menu.json from the
downloaded Brik Oven menu pages (dine-in 24p + focaccia 2p + breakfast 9p + wine 5p).

Every single item, description, price, dietary flag, allergen icon, recommended
add-on, and image link comes directly from the official menu images inspected.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parents[1]

CAT_IMAGES = {
    "Deli - Sourdough Breads": "assets/gallery/deli_02_img_1965.jpg",
    "Deli - Regular Breads": "assets/dishes/deli-sesame-bagel.jpg",
    "Deli - Cheeses": "assets/dishes/deli-fresh-mozzarella.jpg",
    "Garlic Breads": "assets/gallery/gallery_02_563a3574.jpg",
    "Stuffed Garlic Breads": "assets/gallery/gallery_03_563a3716.jpg",
    "Small Bites": "assets/gallery/brunch_06_patatas_el_rancho.jpg",
    "Dips & Dressings": "assets/gallery/gallery_04_10760558112_563a3285.jpg",
    "Salads": "assets/gallery/brunch_11_smoked_beetroot_orange_salad.jpg",
    "Wood-Fired Sourdough Pizzas": "assets/gallery/brunch_05_margherita.jpeg",
    "Calzones": "assets/dishes/calzone-classic.jpg",
    "Vegan Salads": "assets/gallery/brunch_12_tuscan_salad.jpeg",
    "Vegan Garlic Breads": "assets/gallery/gallery_02_563a3574.jpg",
    "Vegan Pizzas": "assets/dishes/vegan-pizza-margherita.jpg",
    "Signature Hot Chocolates": "assets/dishes/bev-belgian-hot-chocolate.jpg",
    "Coffees": "assets/dishes/coffee-cafe-latte.jpg",
    "Cold Brews & Matcha": "assets/dishes/bev-classic-cold-brew.jpg",
    "Craft Beverages": "assets/dishes/bev-craft-lemonade.jpg",
    "Shakes": "assets/gallery/home_04_ram.png",
    "Cold Drinks & Kombucha": "assets/dishes/bev-dirty-cola.jpg",
    "Desserts": "assets/dishes/dessert-classic-tiramisu.jpg",
    "Sundaes": "assets/dishes/dessert-brownie.jpg",
    "Focaccia Sandwiches": "assets/dishes/focaccia-halloumi-and-fig.jpg",
    "Breakfast - Toasties": "assets/dishes/toastie-burrata.jpg",
    "Breakfast - Sourdough Sandwiches": "assets/gallery/brunch_10_reuben_sandwich.jpeg",
    "Breakfast - Bagel Bar": "assets/dishes/deli-sesame-bagel.jpg",
    "Breakfast - Beignets": "assets/gallery/brunch_07_pistachio_cream_praline_maritozzi.jpeg",
    "Wine - Moonshine Meads": "assets/menu_pages/wine/wine_01.png",
    "Wine - Cocktails & Sparkling": "assets/menu_pages/wine/wine_02.png",
    "Wine - House Wines": "assets/menu_pages/wine/wine_03.png",
    "Wine - By The Bottle": "assets/menu_pages/wine/wine_04.png",
}

items: List[Dict[str, Any]] = []
_counters: Dict[str, int] = {}


def add(
    prefix: str,
    name: str,
    category: str,
    description: str,
    price_inr: Optional[int],
    dietary: str,
    source_page: str,
    menu_section: str = "dine_in",
    subcategory: Optional[str] = None,
    prices: Optional[Dict[str, int]] = None,
    allergens: Optional[List[str]] = None,
    tags: Optional[List[str]] = None,
    outlets: Any = "all",
    image: Optional[str] = None,
    recommended_add_on: Optional[str] = None,
    nutrition: Optional[Dict[str, Any]] = None,
    tax_note: str = "exclusive_of_taxes",
) -> None:
    _counters[prefix] = _counters.get(prefix, 0) + 1
    item_id = f"{prefix}-{_counters[prefix]:03d}"
    items.append(
        {
            "id": item_id,
            "name": name,
            "category": category,
            "subcategory": subcategory,
            "description": description,
            "price_inr": price_inr,
            "prices": prices,
            "dietary": dietary,
            "allergens": allergens or [],
            "tags": tags or [],
            "recommended_add_on": recommended_add_on,
            "nutrition": nutrition,
            "outlets": outlets,
            "menu_section": menu_section,
            "tax_note": tax_note,
            "source_page": source_page,
            "image": image,
            "category_image": CAT_IMAGES.get(category),
        }
    )


def dimg(slug: str) -> str:
    return f"assets/dishes/{slug}.jpg"


# ==========================
# DELI (dine_in/page_02.jpg) — All prices inclusive of taxes
# ==========================
P2 = "assets/menu_pages/dine_in/page_02.jpg"
for name, price in [
    ("Artisanal Sourdough", 110),
    ("Whole Wheat Sourdough", 110),
    ("Rosemary & Cheddar Cheese Sourdough", 80),
    ("Honey & Oats Sourdough", 80),
]:
    add("DEL", name, "Deli - Sourdough Breads", "Daily baked from our oven.", price, "veg", P2, menu_section="deli", tax_note="inclusive_of_taxes", tags=["deli", "sourdough"])

add("DEL", "Original Bagels (3 Pcs)", "Deli - Regular Breads", "Soft & chewy, sesame topping, 30% wholewheat.", 160, "veg", P2, menu_section="deli", tax_note="inclusive_of_taxes", image=dimg("deli-sesame-bagel"), tags=["deli", "bagel"])
add("DEL", "Pretzel Bagels (3 Pcs)", "Deli - Regular Breads", "Freshly baked pretzel-style bagels.", 80, "veg", P2, menu_section="deli", tax_note="inclusive_of_taxes", tags=["deli", "bagel"])

for name, price, img in [
    ("Fresh Mozzarella (200g)", 240, dimg("deli-fresh-mozzarella")),
    ("Whey Ricotta (200g)", 180, None),
    ("Burrata (200g)", 125, None),
    ("Pizza Mozzarella (200g)", 250, None),
    ("Sour Cream (200g)", 180, None),
]:
    add("DEL", name, "Deli - Cheeses", "Hand-made fresh cheese made everyday from local cow's milk.", price, "veg", P2, menu_section="deli", tax_note="inclusive_of_taxes", image=img, tags=["deli", "cheese", "in-house"])


# ==========================
# APPETIZERS: GARLIC BREADS & STUFFED (page_04.jpg)
# ==========================
P4 = "assets/menu_pages/dine_in/page_04.jpg"
add("APP", "Garlic Bread", "Garlic Breads", "Sourdough, Garlic, Garlic Butter, Garlic Flakes, Oregano. Served with marinara dip.", 190, "veg", P4, tags=["first-visit", "starter"])
add("APP", "Garlic Bread With Cheese", "Garlic Breads", "Sourdough, Garlic, Mozzarella, Garlic Butter, Garlic Flakes, Oregano. Served with marinara dip.", 250, "veg", P4, tags=["starter"])
add("APP", "Roasted Pepper, Basil, & Feta Garlic Bread", "Garlic Breads", "Sourdough, Garlic, Mozzarella, Roasted Pepper, Garlic Butter, Feta, Garlic Flakes, Oregano, Basil. Served with marinara dip.", 320, "veg", P4, tags=["starter"])

add("APP", "Hot Honey Four Cheese Stuffed Garlic Bread", "Stuffed Garlic Breads", "Four Cheese Stuffed Sourdough, Mozzarella, Garlic, Hot Honey, Parsley. Served with marinara dip.", 350, "veg", P4, allergens=["chilli"], tags=["spicy", "stuffed", "popular"], recommended_add_on="Pepperoni")
add("APP", "Jalapeño Cream Cheese, Corn, & Chilli Stuffed Garlic Bread", "Stuffed Garlic Breads", "Jalapeño Cream Cheese Stuffed Sourdough, Mozzarella, Garlic, Corn, Bird's Eye Chilli, Parsley. Served with marinara dip.", 350, "veg", P4, allergens=["chilli"], tags=["spicy", "stuffed"])
add("APP", "Caramelised Onion, Mushroom, & Basil Stuffed Garlic Bread", "Stuffed Garlic Breads", "Caramelised Onion, Cream Cheese Stuffed Sourdough, Mozzarella, Garlic, Mushroom, Black Olive, Oregano, Basil. Served with marinara dip.", 350, "veg", P4, tags=["stuffed"])
add("APP", "Jalapeño Cream Cheese, Chicken, & Corn Stuffed Garlic Bread", "Stuffed Garlic Breads", "Jalapeño Cream Cheese Stuffed Sourdough, Mozzarella, Garlic, Roasted Chicken, Corn, Bird's Eye Chilli, Parsley. Served with marinara dip.", 390, "non-veg", P4, allergens=["chilli"], tags=["spicy", "stuffed"])
add("APP", "Caramelised Onion, Smoked Chicken, & Olives Stuffed Garlic Bread", "Stuffed Garlic Breads", "Caramelised Onion Cream Cheese Stuffed Sourdough, Mozzarella, Garlic, Smoked Chicken Ham, Black Olive, Oregano, Basil. Served with marinara dip.", 390, "non-veg", P4, tags=["stuffed"])


# ==========================
# SMALL BITES & DIPS (page_05.jpg)
# ==========================
P5 = "assets/menu_pages/dine_in/page_05.jpg"
add("SMB", "Salted French Fries", "Small Bites", "Classic salted crispy French fries.", 310, "veg", P5)
add("SMB", "Parmesan Garlic French Fries", "Small Bites", "Parmesan, Garlic, Italian Seasoning, Parsley.", 350, "veg", P5)
add("SMB", "Burrata And Salsa Verde", "Small Bites", "Burrata, Sourdough Toast, Pesto, Walnuts, Chilli Oil.", 300, "veg", P5, allergens=["chilli", "nuts"], tags=["spicy", "in-house-cheese"])
add("SMB", "Mamma's Ricotta Bombs", "Small Bites", "Ricotta, Parmesan, Parsley, Basil, Marinara Dip.", 350, "veg", P5)
add("SMB", "Mozzarella Fritta", "Small Bites", "Mozzarella, Panko, Parmesan, Parsley, Basil, Marinara Dip.", 380, "egg", P5, allergens=["egg"])
add("SMB", "Chicken Wings (Marinara)", "Small Bites", "Marinara Sauce, Served With Sour Cream.", 445, "non-veg", P5)
add("SMB", "Chicken Wings (Hot Sauce)", "Small Bites", "Hot Sauce, Served With Ranch.", 425, "non-veg", P5, allergens=["chilli"], tags=["spicy"])

for dip in ["Hot Honey", "Pesto", "Marinara", "Ranch", "Blue Cheese Dip", "Hot Sauce", "Mint Feta Dip", "Chilli Garlic Oil", "Smoked Oil"]:
    add("DIP", f"{dip} (Side Dip)", "Dips & Dressings", "House dip/dressing.", 80, "veg", P5)


# ==========================
# SALADS (page_06.jpg)
# ==========================
P6 = "assets/menu_pages/dine_in/page_06.jpg"
add("SAL", "Smoked Beetroot Salad", "Salads", "Spinach, Arugula, Lemon Dill Dressing, Smoked Beetroot, Red Onion, Goat Cheese, Walnut, Truffle Oil.", 390, "veg", P6, allergens=["nuts"], recommended_add_on="Burrata")
add("SAL", "Smoked Vinaigrette Salad", "Salads", "Lollo Rosso, Romaine, Smoked Vinaigrette, Confit Cherry Tomato, Bell Pepper, Red Onion, Feta, Walnut, Green Olive, Parmesan.", 350, "veg", P6, allergens=["nuts"])
add("SAL", "Panzanella", "Salads", "Burrata, Arugula, Smoked Vinaigrette, Toasted Sourdough, Roasted Apple, Red Onion, Basil, Almond.", 400, "veg", P6, allergens=["nuts"])
add("SAL", "Burrata & Fig Salad", "Salads", "Burrata, Fig, Arugula, Smoked Vinaigrette, Fig Jam, Red Paprika, Balsamic Glaze, Walnut, Basil, Chilli Oil, Sea Salt.", 395, "veg", P6, allergens=["chilli", "nuts"], recommended_add_on="Prosciutto")
add("SAL", "Caesar Salad (Classic)", "Salads", "Romaine, Classic Caesar Dressing, Sun-dried Tomato, Black Olive, Parmesan, Croutons.", 295, "egg", P6, allergens=["egg"], recommended_add_on="Bacon")
add("SAL", "Caesar Salad With Chicken & Onion", "Salads", "Romaine, Classic Caesar Dressing, Roasted Chicken, Red Onion, Parmesan, Croutons.", 360, "non-veg", P6, allergens=["egg"])
add("SAL", "Smoked Salmon Salad", "Salads", "Romaine, Arugula, Avocado, Lemon Dill Dressing, Smoked Salmon, Confit Cherry Tomato, Red Onion, Red Paprika, Ricotta, Almond, Caperberries.", 490, "non-veg", P6, allergens=["nuts", "chilli"])


# ==========================
# WOOD-FIRED SOURDOUGH PIZZAS (page_08..page_12)
# ==========================
def pizza(name, desc, mini, med, lg, diet, page, slug, subcat, allergens=None, tags=None, rec=None):
    all_tags = list(tags or []) + ["wood-fired", "sourdough"]
    add(
        "PIZ", name, "Wood-Fired Sourdough Pizzas", desc, med, diet, page,
        subcategory=subcat,
        prices={"mini": mini, "medium": med, "large": lg},
        allergens=allergens, tags=all_tags, image=dimg(slug), recommended_add_on=rec
    )

# page_08
P8 = "assets/menu_pages/dine_in/page_08.jpg"
pizza("Margherita", "San Marzano Tomato, Basil, Parmesan, Fresh Mozzarella, Olive Oil", 225, 365, 555, "veg", P8, "pizza-margherita", "Vegetarian", tags=["signature", "first-visit", "mini-eligible"])
pizza("Margherita 2.0", "San Marzano Tomato, Fresh Mozzarella, Provolone, Parmesan, Bocconcini, Basil, Olive Oil", 260, 420, 635, "veg", P8, "pizza-margherita-2-0", "Vegetarian", tags=["signature"])
pizza("Marinara", "San Marzano Tomato, Black Olive, Garlic, Arugula, Parmesan, Sea Salt, Olive Oil (No Mozzarella Pizza)", 175, 280, 425, "veg", P8, "pizza-marinara", "Vegetarian", tags=["lactose-free-available", "no-mozzarella"])
pizza("The Anna", "San Marzano Tomato, Mozzarella, Red Onion, Red Pepper, Garlic, Jalapeño, Sun-Dried Tomato, Feta, Olive Oil", 260, 420, 635, "veg", P8, "pizza-the-anna", "Vegetarian", allergens=["chilli"], tags=["lactose-free-available", "spicy", "mini-eligible"])
pizza("Quattro Formaggi", "San Marzano Tomato, Mozzarella, Provolone, Blue Cheese, Parmesan", 270, 435, 655, "veg", P8, "pizza-quattro-formaggi", "Vegetarian", tags=["cheese-lovers", "mini-eligible"])

# page_09
P9 = "assets/menu_pages/dine_in/page_09.jpg"
pizza("Smokey Marzano", "San Marzano Tomato, Mozzarella, Sun-Dried Tomato, Garlic, Feta, Olive Oil", 260, 420, 635, "veg", P9, "pizza-smokey-marzano", "Vegetarian", tags=["lactose-free-available", "mini-eligible"])
pizza("Red-Cotta", "San Marzano Tomato, Mozzarella, Spinach, Red Pepper, Garlic, Feta, Olive Oil", 260, 420, 635, "veg", P9, "pizza-red-cotta", "Vegetarian", tags=["lactose-free-available", "mini-eligible"])
pizza("Hawaiian", "San Marzano Tomato, Mozzarella, Smoked Pineapple, Red Onion, Jalapeño, Olive Oil", 260, 420, 635, "veg", P9, "pizza-hawaiian", "Vegetarian", allergens=["chilli"], tags=["lactose-free-available", "spicy", "mini-eligible"], rec="Bacon")
pizza("Farm House", "San Marzano Tomato, Basil, Mozzarella, Red Onion, Tomato, Red Pepper, Jalapeño, Black Olive, Sautéed Mushroom, Garlic, Parmesan, Olive Oil", 260, 420, 635, "veg", P9, "pizza-farm-house", "Vegetarian", allergens=["chilli"], tags=["spicy", "popular"])
pizza("Shrooms (Veg)", "San Marzano Tomato, Mozzarella, Sautéed Mushroom, Arugula, Goat Cheese, Truffle Oil", 280, 450, 680, "veg", P9, "pizza-shrooms-veg", "Vegetarian", tags=["dine-in-exclusive", "signature", "mini-eligible"])
pizza("Massive Vibe", "San Marzano Tomato, Mozzarella, Spinach, Black Olive, Sun-Dried Tomato, Sautéed Mushroom, Olive Oil", 275, 440, 665, "veg", P9, "pizza-massive-vibe", "Vegetarian", tags=["lactose-free-available"])

# page_10
P10 = "assets/menu_pages/dine_in/page_10.jpg"
pizza("Diavola (Veg)", "San Marzano Tomato, Basil, Mozzarella, Grilled Baby Eggplant, Sun-Dried Tomato, Bird's Eye Chilli, Green Chilli, Garlic, Feta, Olive Oil", 285, 465, 700, "veg", P10, "pizza-diavola-veg", "Vegetarian", allergens=["chilli"], tags=["lactose-free-available", "spicy", "mini-eligible"])
pizza("Stracciatello", "San Marzano Tomato, Mozzarella, Confit Cherry Tomato, Pesto, Stracciatella", 260, 420, 635, "veg", P10, "pizza-stracciatello", "Vegetarian", allergens=["nuts"], tags=["dine-in-exclusive"])
pizza("Paneer In A Mood", "San Marzano Tomato, Basil, Mozzarella, Rosemary Lemon Paneer, Blue Cheese, Red Onion, House-Fermented Banana Pepper, Garlic, Olive Oil", 260, 420, 635, "veg", P10, "pizza-paneer-in-a-mood", "Vegetarian")
pizza("Popeye's Paneer", "San Marzano Tomato, Mozzarella, Spinach, Rosemary Lemon Paneer, Garlic Flakes, Olive Oil", 260, 420, 635, "veg", P10, "pizza-popeyes-paneer", "Vegetarian", rec="Burrata")
pizza("Cabo", "San Marzano Tomato, Mozzarella, Corn, Red Paprika, Red Onion, Garlic Flakes, Chimichuri, Sour Cream, Olive Oil", 260, 420, 635, "veg", P10, "pizza-cabo", "Vegetarian")

# page_11
P11 = "assets/menu_pages/dine_in/page_11.jpg"
pizza("Bird In Hand", "San Marzano Tomato, Mozzarella, Roasted Chicken, Red Onion, Bird's Eye Chilli, Blue Cheese Cream, Olive Oil", 260, 420, 635, "non-veg", P11, "pizza-bird-in-hand", "Chicken & Seafood", tags=["mini-eligible"])
pizza("Popeye & Olive Oyl", "San Marzano Tomato, Mozzarella, Roasted Chicken, Spinach, Red Onion, Olive Oil", 260, 420, 635, "non-veg", P11, "pizza-popeye-and-olive-oyl", "Chicken & Seafood", tags=["lactose-free-available", "mini-eligible"])
pizza("Smoked Chicken & Mushroom", "San Marzano Tomato, Basil, Mozzarella, Smoked Chicken Ham, Button Mushroom, Caramelised Onion, Bird's Eye Chilli, Garlic, Olive Oil", 285, 460, 695, "non-veg", P11, "pizza-smoked-chicken-mushroom", "Chicken & Seafood", allergens=["chilli"], tags=["lactose-free-available", "spicy", "mini-eligible"])
pizza("BBQ Chicken", "San Marzano Tomato, Mozzarella, BBQ Chicken, Red Onion, Jalapeño, Garlic, Parmesan, Sour Cream, Parsley, Olive Oil", 260, 420, 635, "non-veg", P11, "pizza-bbq-chicken", "Chicken & Seafood", allergens=["chilli"], tags=["spicy", "mini-eligible"])
pizza("Ultra Marine", "San Marzano Tomato, Mozzarella, Prawns, Squid, Confit Cherry Tomato, Garlic, Basil, Parsley, Chilli Oil", 300, 480, 720, "non-veg", P11, "pizza-ultra-marine", "Chicken & Seafood", tags=["lactose-free-available", "seafood"])
pizza("Pepperoni", "San Marzano Tomato, Mozzarella, Pepperoni", 330, 535, 810, "non-veg", P11, "pizza-pepperoni", "Pork & Beef", allergens=["pork"], tags=["lactose-free-available", "signature"], rec="Hot Honey")

# page_12
P12 = "assets/menu_pages/dine_in/page_12.jpg"
pizza("Streaking Pigs", "San Marzano Tomato, Mozzarella, Crispy Bacon, Caramelised Onion", 330, 535, 810, "non-veg", P12, "pizza-streaking-pigs", "Pork & Beef", allergens=["pork"], tags=["lactose-free-available", "signature"])
pizza("Oink! Oink!", "San Marzano Tomato, Mozzarella, Bacon, Pepperoni, Italian Sausage, Smoked Ham, Parsley", 370, 595, 895, "non-veg", P12, "pizza-oink-oink", "Pork & Beef", allergens=["pork"], tags=["lactose-free-available"])
pizza("OG", "San Marzano Tomato, Mozzarella, Bacon, Pepperoni", 355, 575, 870, "non-veg", P12, "pizza-og", "Pork & Beef", allergens=["pork"], tags=["lactose-free-available", "signature"])
pizza("Diavola (Non-Veg)", "San Marzano Tomato, Basil, Mozzarella, Pepperoni, Jalapeño, Red Onion, Bird's Eye Chilli, Garlic", 355, 575, 870, "non-veg", P12, "pizza-diavola-nv", "Pork & Beef", allergens=["pork", "chilli"], tags=["lactose-free-available", "spicy"])
pizza("Shrooms (Non-Veg)", "San Marzano Tomato, Mozzarella, Sautéed Mushroom, Arugula, Prosciutto Di Parma, Goat Cheese, Truffle Oil", 355, 575, 870, "non-veg", P12, "pizza-shrooms-nv", "Pork & Beef", allergens=["pork"], tags=["dine-in-exclusive", "signature"])
pizza("Chimi Toro", "San Marzano Tomato, Mozzarella, In-House Smoked Beef, Red Onion, Confit Cherry Tomato, Chimichurri, Chilli Garlic Oil", 300, 480, 720, "non-veg", P12, "pizza-chimi-toro", "Pork & Beef", allergens=["beef", "chilli"], tags=["lactose-free-available", "spicy"])


# ==========================
# CALZONES (page_13.jpg)
# ==========================
P13 = "assets/menu_pages/dine_in/page_13.jpg"
add("CAL", "The Classic Calzone", "Calzones", "Sourdough Stuffed With Ricotta, Fresh Mozzarella, Oregano. Topped With San Marzano Tomato, Mozzarella, Parmesan, Basil, Olive Oil. Served With Marinara And Mint Feta Dip.", 700, "veg", P13, image=dimg("calzone-classic"), tags=["oven-baked", "folded-pizza"])
add("CAL", "The Wingman Calzone", "Calzones", "Sourdough Stuffed With Ricotta, Fresh Mozzarella, Smoked Chicken Ham, Hot Sauce, Garlic, Red Onion. Topped With San Marzano Tomato, Mozzarella, Parmesan, Red Paprika, Olive Oil, Parsley. Served With Ranch And Marinara.", 875, "non-veg", P13, allergens=["chilli"], image=dimg("calzone-wingman"), tags=["oven-baked", "spicy", "folded-pizza"])


# ==========================
# VEGAN MENU (page_16..page_17)
# ==========================
P16 = "assets/menu_pages/dine_in/page_16.jpg"
add("VGN", "Vegan Smoked Beetroot Salad", "Vegan Salads", "Spinach, Arugula, Lemon Dill Dressing, Smoked Beetroot, Red Onion, Vegan Feta, Walnut, Truffle Oil.", 390, "vegan", P16, menu_section="vegan", allergens=["nuts"], tags=["vegan", "lactose-free"])
add("VGN", "Vegan Smoked Vinaigrette Salad", "Vegan Salads", "Lollo Rosso, Romaine, Smoked Vinaigrette, Confit Cherry Tomato, Bell Pepper, Red Onion, Vegan Feta, Walnut, Green Olive.", 350, "vegan", P16, menu_section="vegan", allergens=["nuts"], tags=["vegan", "lactose-free"])
add("VGN", "Vegan Garlic Bread", "Vegan Garlic Breads", "Sourdough, Garlic, Smoked Olive Oil, Garlic Flakes, Oregano.", 190, "vegan", P16, menu_section="vegan", tags=["vegan", "lactose-free"])
add("VGN", "Vegan Garlic Bread With Cheese", "Vegan Garlic Breads", "Sourdough, Garlic, Vegan Mozzarella (cashew-based), Smoked Olive Oil, Garlic Flakes, Oregano.", 250, "vegan", P16, menu_section="vegan", allergens=["nuts"], tags=["vegan", "lactose-free"])
add("VGN", "Vegan Roasted Pepper, Basil And Feta Garlic Bread", "Vegan Garlic Breads", "Sourdough, Garlic, Vegan Mozzarella, Roasted Pepper, Smoked Olive Oil, Vegan Feta, Garlic Flakes, Oregano, Basil.", 340, "vegan", P16, menu_section="vegan", allergens=["nuts"], tags=["vegan", "lactose-free"])

P17 = "assets/menu_pages/dine_in/page_17.jpg"
for name, desc, mini, med, lg, slug, alg in [
    ("Vegan Margherita", "San Marzano Tomato, Basil, Vegan Mozzarella (cashew-based), Olive Oil", 225, 365, 555, "vegan-pizza-margherita", ["nuts"]),
    ("Vegan Red Cotta", "San Marzano Tomato, Vegan Mozzarella, Red Pepper, Garlic, Spinach, Vegan Feta, Olive Oil", 260, 420, 635, "vegan-pizza-red-cotta", ["nuts"]),
    ("Vegan Marinara", "San Marzano Tomato, Garlic, Black Olive, Arugula, Olive Oil (No Mozzarella Pizza)", 175, 280, 425, "vegan-pizza-marinara", []),
    ("Vegan Anna Pizza", "San Marzano Tomato, Vegan Mozzarella, Red Pepper, Jalapeño, Red Onion, Garlic, Sun-Dried Tomato, Vegan Feta, Olive Oil", 290, 465, 695, "vegan-pizza-anna", ["nuts", "chilli"]),
    ("Vegan Massive Vibe", "San Marzano Tomato, Vegan Mozzarella, Spinach, Sun-Dried Tomato, Black Olive, Sautéed Mushroom, Olive Oil", 275, 440, 665, "vegan-pizza-massive-vibe", ["nuts"]),
    ("Vegan Briks Farmhouse", "San Marzano Tomato, Basil, Vegan Mozzarella, Red Onion, Tomato, Garlic, Jalapeño, Black Olive, Red Pepper, Sautéed Mushroom, Olive Oil", 260, 420, 635, "vegan-pizza-briks-farmhouse", ["nuts", "chilli"]),
]:
    add("VGN", name, "Vegan Pizzas", desc, med, "vegan", P17, menu_section="vegan", prices={"mini": mini, "medium": med, "large": lg}, allergens=alg, tags=["vegan", "lactose-free", "wood-fired"], image=dimg(slug))


# ==========================
# BEVERAGES: HOT CHOCOLATE, COFFEE, COLD BREW, CRAFT, SHAKES (page_18..page_22)
# ==========================
P18 = "assets/menu_pages/dine_in/page_18.jpg"
add("BEV", "Belgian Hot Chocolate", "Signature Hot Chocolates", "Made with 54.5% Belgian Dark Chocolate (Callebaut Couverture).", 350, "veg", P18, image=dimg("bev-belgian-hot-chocolate"), tags=["signature", "hot"])
add("BEV", "Nutella Hot Chocolate", "Signature Hot Chocolates", "Made with 54.5% Belgian Dark Chocolate and Nutella.", 390, "veg", P18, allergens=["nuts"], image=dimg("bev-nutella-hot-chocolate"), tags=["signature", "hot"])

P19 = "assets/menu_pages/dine_in/page_19.jpg"
for name, price, slug, diet, alg in [
    ("Espresso", 170, "coffee-espresso", "veg", []),
    ("Café Latte", 230, "coffee-cafe-latte", "veg", []),
    ("Long Black", 210, "coffee-long-black", "veg", []),
    ("Cappuccino", 220, "coffee-cappuccino", "veg", []),
    ("Mochaccino", 280, "coffee-mochaccino", "veg", []),
    ("Macchiato", 170, "coffee-macchiato", "veg", []),
    ("Cortado", 200, "coffee-cortado", "veg", []),
    ("Affogato", 220, "coffee-affogato", "egg", ["egg"]),
    ("Iced Latte", 230, "coffee-iced-latte", "veg", []),
    ("Iced Cappuccino", 220, "coffee-iced-cappuccino", "veg", []),
]:
    add("COF", name, "Coffees", "100% arabica beans, brewed to pair with sourdough. Add Oat Milk +Rs 60.", price, diet, P19, allergens=alg, image=dimg(slug), recommended_add_on="Oat Milk (Rs 60)", tags=["coffee"])

P20 = "assets/menu_pages/dine_in/page_20.jpg"
for name, desc, price, slug in [
    ("Classic Cold Brew", "16-Hour Cold-Steeped. Tasting Notes: Dry Fruit, Shiraz, Caramel. Roast: Medium Dark.", 240, "bev-classic-cold-brew"),
    ("Iced Matcha Latte", "Matcha, Honey, Milk.", 260, "bev-iced-matcha-latte"),
    ("Cold Brew Latte", "16-Hour Cold-Steeped Arabica Coffee, Milk.", 260, "bev-cold-brew-latte"),
    ("Vietnamese Iced Coffee", "Cold Brew, Condensed Milk, Rosemary.", 280, "bev-vietnamese-iced-coffee"),
    ("Ginger Cheong Cold Brew", "In-House Fermented Lime & Ginger Cheong, Cold Brew, Orange Juice.", 280, "bev-ginger-cheong-cold-brew"),
]:
    add("BEV", name, "Cold Brews & Matcha", desc, price, "veg", P20, image=dimg(slug), tags=["cold-beverage"])

P21 = "assets/menu_pages/dine_in/page_21.jpg"
for name, desc, price, slug in [
    ("Craft Lemonade", "Lemon Syrup, Lime Juice, Soda, Basil.", 220, "bev-craft-lemonade"),
    ("Raspberry Lemonade", "Raspberry Coulis, Lemon Syrup, Lime Juice, Soda, Nata De Coco, Basil.", 260, "bev-raspberry-lemonade"),
    ("Orange Soda", "Orange Syrup, Lime Juice, Soda, Basil.", 220, "bev-orange-soda"),
    ("Dirty Cola", "Blueberry Coulis, Coke, Lime Salt.", 260, "bev-dirty-cola"),
    ("Iced Tea", "Cold Brew Darjeeling Black, Lemon Syrup, Lime Juice, Rosemary.", 220, "bev-iced-tea"),
]:
    add("BEV", name, "Craft Beverages", desc, price, "veg", P21, image=dimg(slug), tags=["craft-beverage", "cold-beverage"])

P22 = "assets/menu_pages/dine_in/page_22.jpg"
for name, desc, price, diet, alg in [
    ("Cold Coffee Shake", "Cold Brew Coffee, Ice Cream, Dark Chocolate, Chocolate Sauce, Whipped Cream.", 300, "veg", []),
    ("Million Dollar Shake", "Strawberry, Nutella, Ferrero Rocher, Ice Cream, Chocolate Sauce, Whipped Cream, Dark Chocolate.", 340, "veg", ["nuts"]),
    ("Oreo-Licious", "Vanilla Oreo, Chocolate Oreo, Ice Cream, Chocolate Sauce, Whipped Cream.", 310, "veg", []),
    ("High On Caramel", "Dulce De Leche, Peanut Butter, Ice Cream, Caramel Sauce, Whipped Cream, Wafer.", 320, "veg", ["nuts"]),
    ("Nutty But Nice", "Peanut Butter, Vanilla Oreo, Chocolate Oreo, Ice Cream, Chocolate Sauce, Whipped Cream, Wafer.", 320, "veg", ["nuts"]),
    ("The Big Bang Shake", "Chocolate Brownie, Chocolate Fudge, Nutella, Ice Cream, Chocolate Sauce, Whipped Cream, Dark Chocolate.", 340, "egg", ["egg", "nuts"]),
    ("Cookie Monster", "Chocochip Cookie, Ice Cream, Chocolate Sauce, Whipped Cream, Cookie Crumbs.", 300, "egg", ["egg"]),
]:
    add("SHK", name, "Shakes", desc, price, diet, P22, allergens=alg, tags=["shake", "signature"])

add("CLD", "Water 1L", "Cold Drinks & Kombucha", "Packaged drinking water 1L.", 95, "veg", P22)
add("CLD", "Ginger Ale", "Cold Drinks & Kombucha", "Chilled ginger ale.", 160, "veg", P22)
add("CLD", "Soft Drinks", "Cold Drinks & Kombucha", "Coke, Sprite, Diet Coke, Thums Up.", 120, "veg", P22)
for k in ["Yuzu Kombucha", "Cola Kombucha", "Peach Kombucha", "Blueberry Lemonade Kombucha"]:
    add("CLD", k, "Cold Drinks & Kombucha", "Chilled craft kombucha.", 260, "veg", P22, tags=["kombucha"])


# ==========================
# DESSERTS & SUNDAES (page_23..page_24)
# ==========================
P23 = "assets/menu_pages/dine_in/page_23.jpg"
add("DES", "Dark Chocolate Mousse", "Desserts", "55% Dark Chocolate, Coconut Milk, Sea Salt.", 400, "vegan", P23, tags=["vegan", "lactose-free"], image=dimg("dessert-dark-chocolate-mousse"))
add("DES", "Classic Cheesecake", "Desserts", "Buttery Biscuit Crust, Cream Cheese, Whipped Cream, Strawberry Compote.", 400, "veg", P23, image=dimg("dessert-classic-cheesecake"))
add("DES", "Brik Oven Banoffee Pie", "Desserts", "Buttery Biscuit Crust, Sliced Bananas, Dulce De Leche, Whipped Cream, Dark Chocolate.", 400, "veg", P23, image=dimg("dessert-banoffee-pie"))
add("DES", "Lemon Ricotta Cake", "Desserts", "Buttery Biscuit Crust, Ricotta, Lemon, Whipped Cream. Served With Lemon Curd.", 280, "egg", P23, allergens=["egg"], image=dimg("dessert-lemon-ricotta-cake"))
add("DES", "Classic Tiramisu", "Desserts", "Coffee, Lady Finger Biscuit, Kahlua Liqueur, Mascarpone Cheese, Cocoa Dust.", 420, "egg", P23, allergens=["egg"], tags=["signature", "first-visit", "contains-alcohol"], image=dimg("dessert-classic-tiramisu"))
add("DES", "Brownie", "Desserts", "Dark Chocolate, Walnuts, Sea Salt.", 250, "egg", P23, allergens=["egg", "nuts"], recommended_add_on="Ice Cream (Rs 50)", image=dimg("dessert-brownie"))

P24 = "assets/menu_pages/dine_in/page_24.jpg"
add("SUN", "Caramello Sundae", "Sundaes", "Vanilla Ice Cream, Biscuit Crumbs, Dulce De Leche, Banana, Caramel Sauce, Chocolate Wafer.", 340, "veg", P24)
add("SUN", "BBC - Biscuit, Berry & Cheese Sundae", "Sundaes", "Vanilla Ice Cream, Biscuit Crumbs, Cream Cheese, Berry Compote, Lotus Biscoff, Mint.", 370, "veg", P24)
add("SUN", "Café Kahlua Sundae", "Sundaes", "Vanilla Ice Cream, Mascarpone, Coffee, Kahlua Liqueur, Lady Finger Biscuit, Cocoa Dust.", 300, "egg", P24, allergens=["egg"], tags=["contains-alcohol"])
add("SUN", "Brownie Sundae", "Sundaes", "Vanilla Ice Cream, Fudgy Walnut Brownie, Chocolate Sauce, Roasted Almond.", 320, "egg", P24, allergens=["egg", "nuts"])


# ==========================
# FOCACCIA SANDWICHES (promo_02.jpg) — 12 PM to 4 PM daily
# ==========================
PF = "assets/menu_pages/dine_in/promo_02.jpg"
for name, desc, price, diet, alg, slug, rec, kcal, prot in [
    ("Halloumi & Fig Focaccia", "Olive Oil, Fig Preserve, Rucola, Smoked Vinaigrette, Halloumi, Balsamic Roasted Fig, Pomegranate Molasses, Pistachio.", 445, "veg", ["nuts"], "focaccia-halloumi-and-fig", "Prosciutto", 837, 29),
    ("Paneer & Marinara Focaccia", "Olive Oil, Rucola, Smoked Vinaigrette, Rosemary Lemon Paneer, Marinara, Buffalo Stracciatella, Basil.", 445, "veg", [], "focaccia-paneer-and-marinara", "Rosemary Lemon Paneer", 832, 24),
    ("Smoked Chicken & Roasted Pepper Focaccia", "Olive Oil, Caramelised Onion Cream Cheese, Roasted Bell Peppers, Rucola, Smoked Vinaigrette, Smoked Chicken Ham, Buffalo Stracciatella, Balsamic Reduction.", 545, "non-veg", [], "focaccia-smoked-chicken-roasted-pepper", "Bacon", 953, 36),
    ("Chicken Parmigiana Focaccia", "Olive Oil, Parmesan Cream, Fried Chicken, Marinara, Buffalo Stracciatella, Basil.", 545, "non-veg", ["egg"], "focaccia-chicken-parmigiana", "Fried Chicken", 1079, 47),
    ("Sausage & Mustard Focaccia", "Olive Oil, Parmesan Cream, Smoked Salsiccia, Pickled Onion, Balsamic Reduction, Wholegrain Mustard, Parsley.", 645, "non-veg", ["pork"], "focaccia-sausage-and-mustard", "Smoked Salsiccia", 1192, 36),
    ("Mortadella Focaccia", "Olive Oil, Pesto Genovese, Parmesan, Mortadella, Buffalo Stracciatella, Wild Honey, Pistachio.", 645, "non-veg", ["pork", "nuts"], "focaccia-mortadella", "Mortadella", 946, 31),
]:
    add(
        "FOC", name, "Focaccia Sandwiches", desc, price, diet, PF,
        menu_section="focaccia_lunch", allergens=alg, tags=["lunch-12-to-4", "focaccia"],
        image=dimg(slug), recommended_add_on=rec,
        nutrition={"energy_kcal": kcal, "protein_g": prot, "note": "Approximate values per sandwich"}
    )


# ==========================
# BREAKFAST MENU (breakfast/page_02..04)
# ==========================
B2 = "assets/menu_pages/breakfast/page_02.png"
for name, desc, price, diet, alg, slug, rec in [
    ("Bread & Butter Toastie", "Sourdough, Brown Butter.", 80, "veg", [], "toastie-bread-and-butter", None),
    ("Burrata Toastie", "Sourdough, Burrata, Arugula, Smoked Vinaigrette, Confit Cherry Tomato, Smoked Olive Oil, Black Pepper.", 320, "veg", [], "toastie-burrata", None),
    ("Avocado Toastie", "Sourdough, Ricotta, Avocado, Lemon Dill Dressing, Honey, Dill, Olive Oil.", 295, "veg", [], "toastie-avocado", "Soft Egg"),
    ("Wild Mushroom Toastie", "Sourdough, Parmesan Cream, Wild Mushroom, Bocconcini, Truffle Oil, Mesclun, Sea Salt.", 340, "veg", [], "toastie-wild-mushroom", None),
    ("Danish Blue Toastie", "Sourdough, Fig Jam, Blue Cheese, Roasted Fig, Walnut, Balsamic Glaze, Chives, Truffle Oil.", 320, "veg", ["nuts"], "toastie-danish-blue", "Prosciutto"),
    ("Wild Mushroom Toastie Soft Egg", "Sourdough, Parmesan Cream, Wild Mushroom, Soft Boiled Eggs, Truffle Oil, Mesclun, Sea Salt.", 340, "egg", ["egg"], "toastie-wild-mushroom-soft-egg", None),
    ("Turkish Toastie", "Sourdough, Lemon Yogurt, Soft Boiled Eggs, Chilli Oil, Dill, Basil, Black Pepper.", 250, "egg", ["egg", "chilli"], "toastie-turkish", None),
    ("Smoked Beef Toastie", "Sourdough, Cream Cheese, Wholegrain Mustard, Pickled Onion, Smoked Beef.", 380, "non-veg", ["beef"], "toastie-smoked-beef", None),
]:
    add("BF", name, "Breakfast - Toasties", desc, price, diet, B2, menu_section="breakfast", outlets=["indiranagar", "koramangala", "hsr", "palace-road"], allergens=alg, tags=["breakfast", "sourdough"], image=dimg(slug), recommended_add_on=rec)

B3 = "assets/menu_pages/breakfast/page_03.png"
for name, desc, half, full, diet, alg, rec in [
    ("Caprese Sandwich", "Sourdough, Fresh Mozzarella, Marinated Tomato, Pesto.", 205, 310, "veg", ["nuts"], None),
    ("Pepper Paneer Sandwich", "Sourdough, Rosemary-Lemon Paneer, Roasted Pepper, Sun-Dried Tomato, Pickled Onion, Pesto, Parmesan, Cream Cheese.", 330, 495, "veg", ["nuts"], None),
    ("Fried Eggs, Bacon & Caramelised Onion Sandwich", "Sourdough, Fried Eggs, Bacon, Caramelised Onion, Chimichurri, Provolone, Herb Aioli.", 330, 495, "non-veg", ["egg", "pork"], None),
    ("Chicken Club Sandwich", "Sourdough, Smoked Chicken Ham, Romaine, Marinated Tomato, Red Onion, Fried Eggs, Provolone, Parmesan, Cream Cheese.", 310, 470, "non-veg", ["egg"], "Hot Sauce"),
    ("Ham & Cheese Sandwich", "Sourdough, Smoked Ham, Mozzarella, Provolone, Arugula, Herb Aioli.", 345, 520, "non-veg", ["egg", "pork"], None),
    ("Steak Sandwich", "Sourdough, Smoked Beef, Sautéed Spinach, Grilled Onion, Provolone, Arugula, Chimichurri, Italian Dressing.", 395, 595, "non-veg", ["beef", "egg"], None),
]:
    add("BF", name, "Breakfast - Sourdough Sandwiches", desc, full, diet, B3, menu_section="breakfast", outlets=["indiranagar", "koramangala", "hsr", "palace-road"], prices={"half": half, "full": full}, allergens=alg, tags=["breakfast", "sourdough"], recommended_add_on=rec)

B4 = "assets/menu_pages/breakfast/page_04.png"
for name, desc, reg, lg, diet, alg, rec in [
    ("Bagel & Cream Cheese", "Bagel, Cream Cheese. Choose Pretzel or Soft Bagel.", 150, 230, "veg", [], None),
    ("Roasted Vegetables Bagel", "Bagel, Roasted Peppers, Marinated Tomato, Romaine, Confit Cherry Tomato, Red Onion, Arugula, Parmesan Cream, Chives.", 265, 400, "veg", [], None),
    ("Egg Salad Sandwich (Bagel)", "Bagel, Creamy Egg Salad, Marinated Tomato, Romaine, American Cheese, Herb Aioli.", 280, 425, "egg", ["egg"], "Bacon"),
    ("Fried Chicken Bagel", "Bagel, Buttermilk & Pickle Juice Brined Chicken, House-Fermented Banana Pepper, Blue Cheese Cream, Hot Sauce.", None, 565, "non-veg", ["chilli", "egg"], None),
    ("Smoked Salmon Bagel", "Bagel, Smoked Salmon, Pickled Onion, Cucumber Ribbon, Romaine, Caperberries, Cream Cheese, Lemon Zest, Dill.", 395, 595, "non-veg", [], "Avocado"),
    ("Smoked Ham Bagel", "Bagel, Smoked Ham, Roasted Peppers, Marinated Tomato, Arugula, Provolone, Italian Dressing.", 325, 490, "non-veg", ["egg", "pork"], None),
    ("Prosciutto And Cream Cheese Bagel", "Bagel, Prosciutto Di Parma, Arugula, Cream Cheese, Truffle Oil.", 365, 550, "non-veg", ["pork"], None),
]:
    prices_dict = {"large": lg} if reg is None else {"regular": reg, "large": lg}
    add("BF", name, "Breakfast - Bagel Bar", desc, lg, diet, B4, menu_section="breakfast", outlets=["indiranagar", "koramangala", "hsr", "palace-road"], prices=prices_dict, allergens=alg, tags=["breakfast", "bagel"], recommended_add_on=rec)

add("BF", "Lemon Curd Beignet", "Breakfast - Beignets", "Sweet, fluffy, buttery confection concealing a heart of lemon curd cream.", 220, "egg", B4, menu_section="breakfast", outlets=["indiranagar", "koramangala", "hsr", "palace-road"], allergens=["egg"], tags=["breakfast", "sweet"])
add("BF", "Nutella Beignet", "Breakfast - Beignets", "Sweet, fluffy, buttery confection concealing a heart of Nutella cream.", 265, "egg", B4, menu_section="breakfast", outlets=["indiranagar", "koramangala", "hsr", "palace-road"], allergens=["egg", "nuts"], tags=["breakfast", "sweet"])


# ==========================
# INDIRANAGAR WINE & MEAD MENU (wine_01..wine_05) — 21+ only
# ==========================
W1 = "assets/menu_pages/wine/wine_01.png"
for mead in ["Apple Mead", "Coffee Mead", "Hopped Mead", "Traditional Mead", "Guava Chilli Mead", "Grilled Pineapple Mead"]:
    add("WIN", f"Moonshine {mead}", "Wine - Moonshine Meads", "Craft mead (drink better, not bitter). Served to patrons 21+ only.", 350, "veg", W1, menu_section="wine", outlets=["indiranagar"], tags=["alcohol", "21+", "indiranagar-only"])

W2 = "assets/menu_pages/wine/wine_02.png"
for name, desc, glass, pitcher, sub in [
    ("Sangria White", "Sangria with our house white wine", 450, 1099, "Red/White/Rose"),
    ("Sangria Rose", "Sangria with our house rose wine", 450, 1099, "Red/White/Rose"),
    ("Sangria Red", "Sangria with our house red wine", 450, 1099, "Red/White/Rose"),
    ("Viola", "House white, passion fruit, butterfly pea tea", 599, None, "Red/White/Rose"),
    ("Mela", "House white, green apple juice, earl grey, orange, rosemary, lime", 599, None, "Red/White/Rose"),
    ("Marina", "House white, triple sec, spiced blueberry compote, white pear, kafir lime", 599, None, "Red/White/Rose"),
    ("Brulé (Mulled Wine)", "House red, spice mix, maple syrup, orange, spiced black raisins", 599, None, "Red/White/Rose"),
    ("Rossa", "House red, rosemary, orange, triple sec, spices", 599, None, "Red/White/Rose"),
    ("Mimosa", "Sparkling wine, mulled orange, orange juice", 599, 1350, "Sparkling"),
    ("Bellini", "Sparkling wine, pear, peach juice", 599, 1350, "Sparkling"),
]:
    pr = {"glass": glass} if pitcher is None else {"glass": glass, "pitcher": pitcher}
    add("WIN", name, "Wine - Cocktails & Sparkling", desc, glass, "veg", W2, subcategory=sub, prices=pr, menu_section="wine", outlets=["indiranagar"], tags=["alcohol", "21+", "indiranagar-only"])

W3 = "assets/menu_pages/wine/wine_03.png"
for name, desc, glass, bottle, sub in [
    ("Hardys Chardonnay", "Chardonnay | Adelaide Hills, Australia", 450, 2100, "White"),
    ("El Volquete Verdejo", "Verdejo | Toro, Spain", 450, 2100, "White"),
    ("Sula Riesling", "Riesling | Nashik, India", 375, 1700, "White"),
    ("The Daily Dose Sauvignon Blanc", "Sauvignon Blanc | Nashik, India", 450, 2100, "White"),
    ("Hardys Shiraz", "Shiraz | Langhorne Creek, Australia", 450, 2100, "Red"),
    ("El Volquete Tempranillo", "Tempranillo | Toro, Spain", 450, 2100, "Red"),
    ("Sula Shiraz Cabernet", "Shiraz - Cabernet Sauvignon | Nashik, India", 375, 1700, "Red"),
    ("The Daily Dose Cabernet Sauvignon", "Cabernet Sauvignon | Solapur, India", 450, 2100, "Red"),
    ("The Wolftrap Rose", "Shiraz - Grenache - Cinsaut | Franschhoek, South Africa", 650, 3200, "Rose"),
    ("Grover Art Collection Rose", "Shiraz | Bangalore, India", 375, 1700, "Rose"),
]:
    add("WIN", name, "Wine - House Wines", desc, glass, "veg", W3, subcategory=sub, prices={"glass": glass, "bottle": bottle}, menu_section="wine", outlets=["indiranagar"], tags=["alcohol", "21+", "indiranagar-only"])

W4 = "assets/menu_pages/wine/wine_04.png"
W5 = "assets/menu_pages/wine/wine_05.png"
for name, desc, bottle, sub, pg in [
    ("KRSMA Sauvignon Blanc", "Sauvignon Blanc | Hampi Hills, India", 3000, "White", W4),
    ("Little James Basket Press Saint Cosme (White)", "Sauvignon Blanc - Viognier - Muscat of Alexandria | Pays d'Oc, France", 4600, "White", W4),
    ("Grover La Reserve Blanc", "Viognier | Bangalore, India", 1900, "White", W4),
    ("M.A.N Family Wines Padstal Chardonnay", "Chardonnay | Coastal Region, South Africa", 3400, "White", W4),
    ("Tenuta Sant Antonio Scaia Chardonnay", "Garganega - Chardonnay | Veneto, Italy", 4800, "White", W4),
    ("Little James Basket Press Saint Cosme (Red)", "Grenache | Vin de France, France", 4600, "Red", W4),
    ("KRSMA Cabernet Sauvignon", "Cabernet Sauvignon | Bangalore, India", 3700, "Red", W4),
    ("Tenuta Sant Antonio Scaia Corvina", "Corvina | Veneto, Italy", 4800, "Red", W4),
    ("M.A.N Family Wines Bosstok Pinotage", "Pinotage | Coastal Region, South Africa", 3400, "Red", W4),
    ("Saint Clair Marlborough Pinot Noir", "Pinot Noir | Marlborough, New Zealand", 5000, "Red", W5),
    ("Querciabella Chianti Classico", "Sangiovese | Chianti, Italy", 8500, "Red", W5),
    ("Collavini Il Grigio Prosecco", "Pinot Gris - Pinot Grigio - Chardonnay | Friuli-Venezia Giulia, Italy", 5000, "Sparkling", W5),
    ("Chandon Brut", "Pinot Meunier - Pinot Noir - Chardonnay | California, United States", 3000, "Sparkling", W5),
]:
    add("WIN", name, "Wine - By The Bottle", desc, bottle, "veg", pg, subcategory=sub, prices={"bottle": bottle}, menu_section="wine", outlets=["indiranagar"], tags=["alcohol", "21+", "indiranagar-only"])


# ==========================
# ADD-ONS & COMBOS (reference tables)
# ==========================
add_ons = {
    "pizza_dine_in": {
        "source_page": "assets/menu_pages/dine_in/page_14.jpg",
        "veg": [
            {"items": ["Red Bellpepper", "Bird's Eye Chilli", "Onion", "Corn", "Jalapeño", "Black Olive"], "price_inr": 25},
            {"items": ["Caramelised Onion", "Sun-dried Tomato", "Arugula", "Roasted Red Pepper", "Confit Cherry Tomato", "Sautéed Mushroom", "Smoked Pineapple", "Fermented Banana Pepper"], "price_inr": 50},
            {"items": ["Rosemary Lemon Paneer"], "price_inr": 100},
            {"items": ["Goat Cheese", "Pizza Mozzarella", "Fresh Mozzarella", "Parmesan", "Burrata", "Blue Cheese", "Feta", "Ricotta"], "price_inr": 100},
        ],
        "non_veg": [
            {"items": ["Smoked Chicken Ham", "Roasted Chicken", "BBQ Chicken", "Prawn", "Squid"], "price_inr": 100},
            {"items": ["Pepperoni", "Smoked Ham", "Bacon", "Italian Sausage", "Prosciutto", "Smoked Brisket", "Smoked Salmon"], "price_inr": 200},
        ],
    },
    "focaccia_lunch": {
        "source_page": "assets/menu_pages/dine_in/promo_02.jpg",
        "make_it_a_meal": [
            {"option": "Side Salad (Smoked Vinaigrette or Caesar with Chicken & Onion)", "price_inr": 125},
            {"option": "Craft Beverage (Orange Soda / Raspberry Lemonade / Dirty Cola)", "price_inr": 150},
        ],
        "add_ons": [
            {"items": ["Rosemary Lemon Paneer", "Halloumi", "Buffalo Stracciatella"], "price_inr": 100},
            {"items": ["Smoked Chicken Ham"], "price_inr": 100},
            {"items": ["Fried Chicken", "Bacon", "Prosciutto", "Smoked Salsiccia", "Mortadella"], "price_inr": 200},
        ],
    },
    "breakfast": {
        "source_page": "assets/menu_pages/breakfast/page_09.png",
        "veg": [
            {"items": ["Onion", "Marinated Tomato", "Caperberries", "Sautéed Spinach"], "price_inr": 25},
            {"items": ["Roasted Bell Pepper", "Confit Cherry Tomato", "Wild Mushroom", "Avocado"], "price_inr": 50},
            {"items": ["Rosemary Lemon Paneer"], "price_inr": 100},
        ],
        "non_veg": [
            {"items": ["Soft Boiled Egg", "Fried Egg"], "price_inr": 50},
            {"items": ["Smoked Chicken Ham"], "price_inr": 100},
            {"items": ["Pork Ham", "Bacon", "Prosciutto", "Smoked Brisket", "Smoked Salmon"], "price_inr": 200},
        ],
        "cheese": [
            {"items": ["Cream Cheese", "Parmesan", "Provolone", "Ricotta", "Fresh Mozzarella"], "price_inr": 100},
        ],
        "sauces_dips": [
            {"items": ["Fig Jam", "Truffle Oil", "Marinara", "Blue Cheese Dip", "Parmesan Cream", "Lemon Curd", "Lemon Yogurt"], "price_inr": 80},
        ],
    },
    "coffee": {"oat_milk_inr": 60, "source_page": "assets/menu_pages/dine_in/page_19.jpg"},
}

payload = {
    "brand": "Brik Oven",
    "currency": "INR",
    "notes": [
        "All dine-in, vegan, focaccia, breakfast prices are exclusive of taxes unless noted.",
        "Deli prices (page_02.jpg) are inclusive of taxes.",
        "All pizzas contain gluten.",
        "Wine & mead menu is listed for Indiranagar; served only to patrons 21+ years of age.",
    ],
    "total_items": len(items),
    "items_with_cropped_photo": sum(1 for x in items if x["image"]),
    "categories": sorted({x["category"] for x in items}),
    "items": items,
    "add_ons": add_ons,
}

dest = ROOT / "menu.json"
dest.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Wrote {len(items)} menu items ({payload['items_with_cropped_photo']} with cropped studio photos) -> {dest}")
