"""
=============================================================================
  Recipe Remix - Fridge-to-Feed Meal Helper
=============================================================================
  To run this project: Execute this file (recipe_remix.py)
  Execution command (Ed/Mac/Linux): python3 recipe_remix.py
  Execution command (Windows Local): python recipe_remix.py

  Features:
    - 25 starter recipes stored in a local JSON database
    - Scoring engine  : match %, rarity penalty, completeness bonus
    - Auto difficulty : Easy / Medium / Hard (calculated, not stored)
    - Pantry inventory with quantities
    - Serving size scaler
    - Multi-recipe meal planner with recursive feasibility check
    - Add your own recipes
    - Cook history log (written to file, LO9 file I/O)
    - Analytics dashboard (LO7: max, min, count, sum, traverse)
    - Shopping list export (single recipe or combined plan)
    - Diet, cuisine, and difficulty filters
    - Recursive substitution resolver (LO8)

  Run tests:  python recipe_remix.py --test
=============================================================================
"""

import json
import os
import sys
import io
from datetime import datetime

# Fix Unicode rendering on Windows terminals
if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if sys.stderr.encoding and sys.stderr.encoding.lower() != "utf-8":
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


# ===========================================================================
# SECTION 0 - CONFIGURATION & CONSTANTS
# ===========================================================================

RECIPES_FILE       = "recipes.json"
PANTRY_FILE        = "pantry.json"
HISTORY_FILE       = "cook_history.json"
SHOPPING_LIST_FILE = "shopping_list.txt"
MEAL_PLAN_FILE     = "meal_plan.json"

ALL_MEAT_CATEGORIES = ["Beef", "Chicken", "Lamb", "Pork", "Seafood", "Goat"]

# Ingredients considered rare/exotic - used to penalise difficulty score
RARE_INGREDIENTS = {
    "saffron", "truffle", "anchovies", "capers", "miso paste", "tahini",
    "gochujang", "fish sauce", "oyster sauce", "tamarind", "galangal",
    "lemongrass", "bonito flakes", "shrimp paste", "preserved lemon",
    "black garlic", "ras el hanout", "sumac"
}

# Maps an ingredient -> list of possible substitutes (used recursively)
SUBSTITUTIONS = {
    "garlic":          ["garlic powder", "garlic flakes"],
    "butter":          ["margarine", "coconut oil", "olive oil"],
    "eggs":            ["chia egg (1 tbsp chia + 3 tbsp water)", "flax egg"],
    "egg":             ["chia egg (1 tbsp chia + 3 tbsp water)", "flax egg"],
    "milk":            ["soy milk", "oat milk", "almond milk"],
    "soy sauce":       ["tamari", "coconut aminos"],
    "flour":           ["almond flour", "rice flour"],
    "lemon":           ["lime juice", "white wine vinegar"],
    "onion":           ["onion powder", "shallots", "leek"],
    "olive oil":       ["vegetable oil", "canola oil", "sunflower oil"],
    "tomato":          ["canned crushed tomatoes", "red capsicum"],
    "heavy cream":     ["evaporated milk", "coconut cream"],
    "cream":           ["evaporated milk", "coconut cream"],
    "parmesan":        ["nutritional yeast", "pecorino", "aged cheddar"],
    "chicken broth":   ["vegetable stock"],
    "vegetable stock": ["chicken broth"],
    "bacon":           ["pancetta", "turkey bacon", "smoked tempeh"],
    "beef mince":      ["turkey mince", "lentils", "mushrooms"],
    "coconut milk":    ["heavy cream", "evaporated milk"],
    "rice vinegar":    ["white wine vinegar", "apple cider vinegar"],
    "sesame oil":      ["toasted sesame oil", "olive oil"],
    "ginger":          ["ground ginger"],
    "spring onions":   ["chives", "leek", "onion"],
    "mozzarella":      ["bocconcini", "burrata", "provolone"],
    "feta cheese":     ["ricotta salata", "goat cheese", "halloumi"],
    "sour cream":      ["greek yogurt", "creme fraiche"],
}

# Global filter state - shared across the whole program (LO6: globals)
ACTIVE_FILTERS = {
    "diet":        None,    # None | "Veg" | "Egg" | "Non-Veg"
    "non_veg_sub": [],      # specific meat subcategories when diet = Non-Veg
    "cuisines":    [],      # list of area/cuisine strings
    "difficulty":  None,    # None | "Easy" | "Medium" | "Hard"
}

# I have used load_meal_plan() and save_meal_plan() to manage state daywise.
# The structure in MEAL_PLAN_FILE will be:
# { "YYYY-MM-DD": { "Breakfast": recipe_dict|None, "Lunch": recipe_dict|None, "Dinner": recipe_dict|None, "Snack": recipe_dict|None } }

# Cached last search results - used by Shopping List export
_last_search_results = []


# ===========================================================================
# SECTION 1 - STARTER RECIPE DATA  (written to file on first run)
# ===========================================================================

STARTER_RECIPES = [
    {
        "id": "SR001", "name": "Spaghetti Carbonara",
        "category": "Pasta", "area": "Italian", "servings": 4,
        "ingredients": [
            {"name": "spaghetti",    "amount": 200, "unit": "g"},
            {"name": "eggs",         "amount": 3,   "unit": "whole"},
            {"name": "parmesan",     "amount": 50,  "unit": "g"},
            {"name": "bacon",        "amount": 150, "unit": "g"},
            {"name": "garlic",       "amount": 2,   "unit": "cloves"},
            {"name": "black pepper", "amount": 1,   "unit": "tsp"},
        ]
    },
    {
        "id": "SR002", "name": "Chicken Fried Rice",
        "category": "Chicken", "area": "Chinese", "servings": 4,
        "ingredients": [
            {"name": "rice",           "amount": 2,   "unit": "cups"},
            {"name": "chicken breast", "amount": 300, "unit": "g"},
            {"name": "eggs",           "amount": 2,   "unit": "whole"},
            {"name": "soy sauce",      "amount": 3,   "unit": "tbsp"},
            {"name": "garlic",         "amount": 3,   "unit": "cloves"},
            {"name": "onion",          "amount": 1,   "unit": "whole"},
            {"name": "vegetable oil",  "amount": 2,   "unit": "tbsp"},
            {"name": "spring onions",  "amount": 2,   "unit": "stalks"},
        ]
    },
    {
        "id": "SR003", "name": "Vegetable Stir Fry",
        "category": "Vegetarian", "area": "Chinese", "servings": 2,
        "ingredients": [
            {"name": "broccoli",      "amount": 150, "unit": "g"},
            {"name": "carrot",        "amount": 1,   "unit": "whole"},
            {"name": "bell pepper",   "amount": 1,   "unit": "whole"},
            {"name": "soy sauce",     "amount": 2,   "unit": "tbsp"},
            {"name": "garlic",        "amount": 2,   "unit": "cloves"},
            {"name": "ginger",        "amount": 1,   "unit": "tsp"},
            {"name": "sesame oil",    "amount": 1,   "unit": "tbsp"},
            {"name": "vegetable oil", "amount": 1,   "unit": "tbsp"},
        ]
    },
    {
        "id": "SR004", "name": "Classic Pancakes",
        "category": "Breakfast", "area": "American", "servings": 4,
        "ingredients": [
            {"name": "flour",         "amount": 1,   "unit": "cup"},
            {"name": "milk",          "amount": 1,   "unit": "cup"},
            {"name": "eggs",          "amount": 1,   "unit": "whole"},
            {"name": "butter",        "amount": 2,   "unit": "tbsp"},
            {"name": "baking powder", "amount": 1,   "unit": "tsp"},
            {"name": "sugar",         "amount": 1,   "unit": "tbsp"},
            {"name": "salt",          "amount": 0.5, "unit": "tsp"},
        ]
    },
    {
        "id": "SR005", "name": "French Omelette",
        "category": "Breakfast", "area": "French", "servings": 1,
        "ingredients": [
            {"name": "eggs",   "amount": 3,   "unit": "whole"},
            {"name": "butter", "amount": 1,   "unit": "tbsp"},
            {"name": "salt",   "amount": 0.5, "unit": "tsp"},
            {"name": "pepper", "amount": 0.5, "unit": "tsp"},
            {"name": "chives", "amount": 1,   "unit": "tbsp"},
        ]
    },
    {
        "id": "SR006", "name": "Tomato Pasta",
        "category": "Pasta", "area": "Italian", "servings": 4,
        "ingredients": [
            {"name": "pasta",     "amount": 200, "unit": "g"},
            {"name": "tomato",    "amount": 4,   "unit": "whole"},
            {"name": "garlic",    "amount": 3,   "unit": "cloves"},
            {"name": "olive oil", "amount": 3,   "unit": "tbsp"},
            {"name": "basil",     "amount": 10,  "unit": "g"},
            {"name": "parmesan",  "amount": 30,  "unit": "g"},
            {"name": "salt",      "amount": 1,   "unit": "tsp"},
        ]
    },
    {
        "id": "SR007", "name": "Grilled Cheese Sandwich",
        "category": "Snack", "area": "American", "servings": 1,
        "ingredients": [
            {"name": "bread",   "amount": 2,  "unit": "slices"},
            {"name": "cheddar", "amount": 60, "unit": "g"},
            {"name": "butter",  "amount": 1,  "unit": "tbsp"},
        ]
    },
    {
        "id": "SR008", "name": "Chicken Curry",
        "category": "Chicken", "area": "Indian", "servings": 4,
        "ingredients": [
            {"name": "chicken breast", "amount": 500, "unit": "g"},
            {"name": "onion",          "amount": 2,   "unit": "whole"},
            {"name": "tomato",         "amount": 2,   "unit": "whole"},
            {"name": "garlic",         "amount": 4,   "unit": "cloves"},
            {"name": "ginger",         "amount": 1,   "unit": "tbsp"},
            {"name": "curry powder",   "amount": 2,   "unit": "tbsp"},
            {"name": "coconut milk",   "amount": 400, "unit": "ml"},
            {"name": "vegetable oil",  "amount": 2,   "unit": "tbsp"},
            {"name": "salt",           "amount": 1,   "unit": "tsp"},
            {"name": "coriander",      "amount": 10,  "unit": "g"},
        ]
    },
    {
        "id": "SR009", "name": "Caesar Salad",
        "category": "Side", "area": "American", "servings": 2,
        "ingredients": [
            {"name": "romaine lettuce", "amount": 200, "unit": "g"},
            {"name": "parmesan",        "amount": 30,  "unit": "g"},
            {"name": "croutons",        "amount": 50,  "unit": "g"},
            {"name": "caesar dressing", "amount": 3,   "unit": "tbsp"},
            {"name": "lemon",           "amount": 0.5, "unit": "whole"},
        ]
    },
    {
        "id": "SR010", "name": "Beef Tacos",
        "category": "Beef", "area": "Mexican", "servings": 4,
        "ingredients": [
            {"name": "beef mince",   "amount": 400, "unit": "g"},
            {"name": "taco shells",  "amount": 8,   "unit": "whole"},
            {"name": "onion",        "amount": 1,   "unit": "whole"},
            {"name": "garlic",       "amount": 2,   "unit": "cloves"},
            {"name": "cumin",        "amount": 1,   "unit": "tsp"},
            {"name": "chili powder", "amount": 1,   "unit": "tsp"},
            {"name": "tomato",       "amount": 2,   "unit": "whole"},
            {"name": "cheese",       "amount": 100, "unit": "g"},
            {"name": "sour cream",   "amount": 50,  "unit": "ml"},
            {"name": "lettuce",      "amount": 50,  "unit": "g"},
        ]
    },
    {
        "id": "SR011", "name": "Mushroom Risotto",
        "category": "Vegetarian", "area": "Italian", "servings": 4,
        "ingredients": [
            {"name": "arborio rice",    "amount": 300,  "unit": "g"},
            {"name": "mushrooms",       "amount": 300,  "unit": "g"},
            {"name": "onion",           "amount": 1,    "unit": "whole"},
            {"name": "garlic",          "amount": 2,    "unit": "cloves"},
            {"name": "white wine",      "amount": 100,  "unit": "ml"},
            {"name": "vegetable stock", "amount": 1000, "unit": "ml"},
            {"name": "parmesan",        "amount": 50,   "unit": "g"},
            {"name": "butter",          "amount": 2,    "unit": "tbsp"},
            {"name": "olive oil",       "amount": 2,    "unit": "tbsp"},
            {"name": "thyme",           "amount": 1,    "unit": "tsp"},
        ]
    },
    {
        "id": "SR012", "name": "Banana Smoothie",
        "category": "Breakfast", "area": "American", "servings": 2,
        "ingredients": [
            {"name": "banana", "amount": 2,   "unit": "whole"},
            {"name": "milk",   "amount": 1,   "unit": "cup"},
            {"name": "honey",  "amount": 1,   "unit": "tbsp"},
            {"name": "yogurt", "amount": 100, "unit": "g"},
        ]
    },
    {
        "id": "SR013", "name": "Avocado Toast",
        "category": "Breakfast", "area": "American", "servings": 2,
        "ingredients": [
            {"name": "bread",        "amount": 2,   "unit": "slices"},
            {"name": "avocado",      "amount": 1,   "unit": "whole"},
            {"name": "lemon",        "amount": 0.5, "unit": "whole"},
            {"name": "salt",         "amount": 0.5, "unit": "tsp"},
            {"name": "pepper",       "amount": 0.5, "unit": "tsp"},
            {"name": "chili flakes", "amount": 0.5, "unit": "tsp"},
        ]
    },
    {
        "id": "SR014", "name": "Greek Salad",
        "category": "Side", "area": "Greek", "servings": 4,
        "ingredients": [
            {"name": "tomato",      "amount": 3,   "unit": "whole"},
            {"name": "cucumber",    "amount": 1,   "unit": "whole"},
            {"name": "feta cheese", "amount": 150, "unit": "g"},
            {"name": "olives",      "amount": 80,  "unit": "g"},
            {"name": "red onion",   "amount": 0.5, "unit": "whole"},
            {"name": "olive oil",   "amount": 3,   "unit": "tbsp"},
            {"name": "oregano",     "amount": 1,   "unit": "tsp"},
            {"name": "lemon",       "amount": 0.5, "unit": "whole"},
        ]
    },
    {
        "id": "SR015", "name": "Lemon Garlic Pasta",
        "category": "Pasta", "area": "Italian", "servings": 2,
        "ingredients": [
            {"name": "pasta",     "amount": 200, "unit": "g"},
            {"name": "garlic",    "amount": 4,   "unit": "cloves"},
            {"name": "lemon",     "amount": 1,   "unit": "whole"},
            {"name": "olive oil", "amount": 3,   "unit": "tbsp"},
            {"name": "parmesan",  "amount": 30,  "unit": "g"},
            {"name": "parsley",   "amount": 10,  "unit": "g"},
            {"name": "salt",      "amount": 1,   "unit": "tsp"},
            {"name": "pepper",    "amount": 0.5, "unit": "tsp"},
        ]
    },
    {
        "id": "SR016", "name": "Creamy Potato Soup",
        "category": "Side", "area": "British", "servings": 4,
        "ingredients": [
            {"name": "potato",        "amount": 4,   "unit": "whole"},
            {"name": "onion",         "amount": 1,   "unit": "whole"},
            {"name": "garlic",        "amount": 2,   "unit": "cloves"},
            {"name": "chicken broth", "amount": 500, "unit": "ml"},
            {"name": "milk",          "amount": 200, "unit": "ml"},
            {"name": "butter",        "amount": 2,   "unit": "tbsp"},
            {"name": "sour cream",    "amount": 50,  "unit": "ml"},
            {"name": "chives",        "amount": 10,  "unit": "g"},
        ]
    },
    {
        "id": "SR017", "name": "Egg Fried Rice",
        "category": "Vegetarian", "area": "Chinese", "servings": 2,
        "ingredients": [
            {"name": "rice",          "amount": 2, "unit": "cups"},
            {"name": "eggs",          "amount": 2, "unit": "whole"},
            {"name": "soy sauce",     "amount": 2, "unit": "tbsp"},
            {"name": "garlic",        "amount": 2, "unit": "cloves"},
            {"name": "sesame oil",    "amount": 1, "unit": "tsp"},
            {"name": "spring onions", "amount": 2, "unit": "stalks"},
            {"name": "vegetable oil", "amount": 1, "unit": "tbsp"},
        ]
    },
    {
        "id": "SR018", "name": "Butter Chicken",
        "category": "Chicken", "area": "Indian", "servings": 4,
        "ingredients": [
            {"name": "chicken breast", "amount": 500, "unit": "g"},
            {"name": "butter",         "amount": 3,   "unit": "tbsp"},
            {"name": "onion",          "amount": 1,   "unit": "whole"},
            {"name": "garlic",         "amount": 4,   "unit": "cloves"},
            {"name": "ginger",         "amount": 1,   "unit": "tbsp"},
            {"name": "tomato",         "amount": 3,   "unit": "whole"},
            {"name": "heavy cream",    "amount": 100, "unit": "ml"},
            {"name": "garam masala",   "amount": 2,   "unit": "tsp"},
            {"name": "cumin",          "amount": 1,   "unit": "tsp"},
            {"name": "coriander",      "amount": 10,  "unit": "g"},
            {"name": "salt",           "amount": 1,   "unit": "tsp"},
        ]
    },
    {
        "id": "SR019", "name": "Margherita Pizza",
        "category": "Vegetarian", "area": "Italian", "servings": 2,
        "ingredients": [
            {"name": "pizza dough",  "amount": 250, "unit": "g"},
            {"name": "tomato sauce", "amount": 100, "unit": "ml"},
            {"name": "mozzarella",   "amount": 125, "unit": "g"},
            {"name": "basil",        "amount": 10,  "unit": "g"},
            {"name": "olive oil",    "amount": 1,   "unit": "tbsp"},
            {"name": "salt",         "amount": 0.5, "unit": "tsp"},
        ]
    },
    {
        "id": "SR020", "name": "French Toast",
        "category": "Breakfast", "area": "French", "servings": 2,
        "ingredients": [
            {"name": "bread",           "amount": 4,   "unit": "slices"},
            {"name": "eggs",            "amount": 2,   "unit": "whole"},
            {"name": "milk",            "amount": 0.5, "unit": "cup"},
            {"name": "butter",          "amount": 1,   "unit": "tbsp"},
            {"name": "cinnamon",        "amount": 0.5, "unit": "tsp"},
            {"name": "sugar",           "amount": 1,   "unit": "tbsp"},
            {"name": "vanilla extract", "amount": 0.5, "unit": "tsp"},
        ]
    },
    {
        "id": "SR021", "name": "Shakshuka",
        "category": "Breakfast", "area": "Moroccan", "servings": 2,
        "ingredients": [
            {"name": "eggs",        "amount": 4,  "unit": "whole"},
            {"name": "tomato",      "amount": 4,  "unit": "whole"},
            {"name": "onion",       "amount": 1,  "unit": "whole"},
            {"name": "garlic",      "amount": 3,  "unit": "cloves"},
            {"name": "bell pepper", "amount": 1,  "unit": "whole"},
            {"name": "cumin",       "amount": 1,  "unit": "tsp"},
            {"name": "paprika",     "amount": 1,  "unit": "tsp"},
            {"name": "olive oil",   "amount": 2,  "unit": "tbsp"},
            {"name": "feta cheese", "amount": 50, "unit": "g"},
        ]
    },
    {
        "id": "SR022", "name": "Beef Stir Fry",
        "category": "Beef", "area": "Chinese", "servings": 4,
        "ingredients": [
            {"name": "beef strips",   "amount": 400, "unit": "g"},
            {"name": "broccoli",      "amount": 200, "unit": "g"},
            {"name": "soy sauce",     "amount": 3,   "unit": "tbsp"},
            {"name": "oyster sauce",  "amount": 2,   "unit": "tbsp"},
            {"name": "garlic",        "amount": 3,   "unit": "cloves"},
            {"name": "ginger",        "amount": 1,   "unit": "tsp"},
            {"name": "sesame oil",    "amount": 1,   "unit": "tbsp"},
            {"name": "vegetable oil", "amount": 2,   "unit": "tbsp"},
            {"name": "cornstarch",    "amount": 1,   "unit": "tbsp"},
        ]
    },
    {
        "id": "SR023", "name": "Caprese Salad",
        "category": "Vegetarian", "area": "Italian", "servings": 4,
        "ingredients": [
            {"name": "tomato",     "amount": 3,   "unit": "whole"},
            {"name": "mozzarella", "amount": 250, "unit": "g"},
            {"name": "basil",      "amount": 15,  "unit": "g"},
            {"name": "olive oil",  "amount": 2,   "unit": "tbsp"},
            {"name": "salt",       "amount": 0.5, "unit": "tsp"},
            {"name": "pepper",     "amount": 0.5, "unit": "tsp"},
        ]
    },
    {
        "id": "SR024", "name": "Dal Tadka",
        "category": "Vegetarian", "area": "Indian", "servings": 4,
        "ingredients": [
            {"name": "red lentils", "amount": 200, "unit": "g"},
            {"name": "onion",       "amount": 1,   "unit": "whole"},
            {"name": "tomato",      "amount": 2,   "unit": "whole"},
            {"name": "garlic",      "amount": 3,   "unit": "cloves"},
            {"name": "ginger",      "amount": 1,   "unit": "tsp"},
            {"name": "cumin",       "amount": 1,   "unit": "tsp"},
            {"name": "turmeric",    "amount": 0.5, "unit": "tsp"},
            {"name": "butter",      "amount": 2,   "unit": "tbsp"},
            {"name": "salt",        "amount": 1,   "unit": "tsp"},
            {"name": "coriander",   "amount": 10,  "unit": "g"},
        ]
    },
    {
        "id": "SR025", "name": "Chocolate Mug Cake",
        "category": "Dessert", "area": "American", "servings": 1,
        "ingredients": [
            {"name": "flour",           "amount": 4,   "unit": "tbsp"},
            {"name": "cocoa powder",    "amount": 2,   "unit": "tbsp"},
            {"name": "sugar",           "amount": 4,   "unit": "tbsp"},
            {"name": "milk",            "amount": 3,   "unit": "tbsp"},
            {"name": "vegetable oil",   "amount": 3,   "unit": "tbsp"},
            {"name": "eggs",            "amount": 1,   "unit": "whole"},
            {"name": "vanilla extract", "amount": 0.5, "unit": "tsp"},
            {"name": "baking powder",   "amount": 0.5, "unit": "tsp"},
        ]
    },
]


# ===========================================================================
# SECTION 2 - DATA LAYER  (load / save / init)
# ===========================================================================

def initialise_recipes():
    """Write starter recipes to file if the database does not exist yet."""
    if not os.path.exists(RECIPES_FILE):
        save_recipes(STARTER_RECIPES)
        print(f"   [i] Created recipe database with {len(STARTER_RECIPES)} starter recipes.\n")

def load_recipes():
    """Load all recipes from the local JSON file."""
    try:
        with open(RECIPES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        print(f"\n   [!] Could not parse '{RECIPES_FILE}': {e}")
        return []

def save_recipes(recipes):
    """Persist the recipe list to disk."""
    with open(RECIPES_FILE, "w", encoding="utf-8") as f:
        json.dump(recipes, f, indent=2, ensure_ascii=False)

def load_pantry():
    """Load pantry inventory: {ingredient_name (str): quantity (float)}."""
    try:
        with open(PANTRY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_pantry(pantry):
    """Persist the pantry dict to disk."""
    with open(PANTRY_FILE, "w", encoding="utf-8") as f:
        json.dump(pantry, f, indent=2, ensure_ascii=False)

def load_history():
    """Load cook history as a list of log entry dicts."""
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []

def save_history(history):
    """Persist the cook history list to disk."""
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(history, f, indent=2, ensure_ascii=False)

def load_meal_plan():
    """Load meal plan dictionary from disk."""
    try:
        with open(MEAL_PLAN_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}

def save_meal_plan(plan):
    """Persist meal plan dictionary to disk."""
    with open(MEAL_PLAN_FILE, "w", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False)

def get_ingredient_names(recipe):
    """Return a list of normalised (lowercase) ingredient names for a recipe."""
    return [i["name"].lower() for i in recipe.get("ingredients", [])]

def get_all_areas():
    """Return a sorted list of unique cuisine areas from the database."""
    areas = set()
    for r in load_recipes():
        area = r.get("area", "")
        if area:
            areas.add(area)
    return sorted(areas)


# ===========================================================================
# SECTION 3 - SCORING ENGINE & AUTO DIFFICULTY RATER
# ===========================================================================

def calculate_difficulty(recipe):
    """
    Auto-rate recipe difficulty as Easy, Medium, or Hard.

    Algorithm:
      difficulty_score = ingredient_count + (rare_ingredient_count * 3)
      <= 7   -> Easy
      <= 13  -> Medium
      > 13   -> Hard

    This is computed on-the-fly and never stored in the recipe dict.
    """
    ingredients = recipe.get("ingredients", [])
    total       = len(ingredients)
    rare_count  = sum(1 for i in ingredients if i["name"].lower() in RARE_INGREDIENTS)
    score       = total + (rare_count * 3)

    if score <= 7:
        return "Easy"
    elif score <= 13:
        return "Medium"
    else:
        return "Hard"

def score_recipe(recipe, pantry_names):
    """
    Calculate a numeric match score (0 – 100) for a recipe.

    Breakdown:
      Base 80 pts  : proportion of ingredients present in pantry
      Bonus 20 pts : awarded only if ALL ingredients are present
      Penalty      : -5 per rare ingredient that is missing

    Returns: (score float, matched list, missing list)
    """
    ing_names = get_ingredient_names(recipe)
    total     = len(ing_names)
    if total == 0:
        return 0.0, [], []

    # LO7: traverse list, count matched vs missing
    matched = [name for name in ing_names if name in pantry_names]
    missing = [name for name in ing_names if name not in pantry_names]

    base         = (len(matched) / total) * 80
    completeness = 20.0 if not missing else 0.0
    rare_penalty = sum(5 for m in missing if m in RARE_INGREDIENTS)

    score = max(0.0, min(100.0, round(base + completeness - rare_penalty, 1)))
    return score, matched, missing


# ===========================================================================
# SECTION 4 - RECURSIVE SUBSTITUTION RESOLVER  (LO8)
# ===========================================================================

def resolve_substitutions(ingredient, visited=None):
    """
    Recursively resolve all substitution options for a given ingredient.

    Uses a 'visited' set (passed through each recursive call) to prevent
    infinite loops where A substitutes B and B substitutes A.

    Base case : ingredient already in visited set  -> return []
    Recursive : get direct substitutes, then recurse on each substitute key

    Returns a flat list of all reachable substitutes.
    """
    if visited is None:
        visited = set()

    key = ingredient.lower()
    if key in visited:
        return []                       # base case - stop recursion

    visited.add(key)

    direct_subs = SUBSTITUTIONS.get(key, [])
    all_options  = list(direct_subs)

    for sub in direct_subs:
        # Clean description text like "garlic powder (use half)" -> "garlic powder"
        sub_key = sub.split("(")[0].strip().lower()
        nested  = resolve_substitutions(sub_key, visited)     # recursive call
        for option in nested:
            if option not in all_options:
                all_options.append(option)

    return all_options


# ===========================================================================
# SECTION 5 - FILTERS
# ===========================================================================

def is_recipe_allowed(recipe):
    """
    Return True if the recipe passes all currently active filters.
    Checks diet, cuisine (area), and difficulty.
    """
    cat  = recipe.get("category", "")
    area = recipe.get("area", "")

    # Diet filter
    if ACTIVE_FILTERS["diet"] == "Veg":
        if cat in ALL_MEAT_CATEGORIES:
            return False
    elif ACTIVE_FILTERS["diet"] == "Egg":
        if cat in ALL_MEAT_CATEGORIES:
            return False
    elif ACTIVE_FILTERS["diet"] == "Non-Veg":
        subs = ACTIVE_FILTERS["non_veg_sub"]
        if subs and cat not in subs:
            return False

    # Cuisine filter
    if ACTIVE_FILTERS["cuisines"]:
        if area not in ACTIVE_FILTERS["cuisines"]:
            return False

    # Difficulty filter
    if ACTIVE_FILTERS["difficulty"]:
        if calculate_difficulty(recipe) != ACTIVE_FILTERS["difficulty"]:
            return False

    return True

def show_active_filters():
    """Print the current filter state on a single summary line."""
    diet = ACTIVE_FILTERS["diet"] or "Any"
    if ACTIVE_FILTERS["diet"] == "Non-Veg" and ACTIVE_FILTERS["non_veg_sub"]:
        diet += f" ({', '.join(ACTIVE_FILTERS['non_veg_sub'])})"
    cuisines   = ", ".join(ACTIVE_FILTERS["cuisines"]) if ACTIVE_FILTERS["cuisines"] else "Any"
    difficulty = ACTIVE_FILTERS["difficulty"] or "Any"
    print(f"   Filters  ->  Diet: {diet}  |  Cuisine: {cuisines}  |  Difficulty: {difficulty}")

def configure_filters():
    """Interactive sub-menu to configure ACTIVE_FILTERS."""
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("===========================================================================")
        print("   CONFIGURE FILTERS")
        print("===========================================================================")
        show_active_filters()
        print("---------------------------------------------------------------------------")
        print("   [1] Diet Filter")
        print("   [2] Cuisine Filter")
        print("   [3] Difficulty Filter")
        print("   [4] Clear All Filters")
        print("   [5] Back")
        print("---------------------------------------------------------------------------")
        choice = input("   Select: ").strip()

        if choice == "1":
            _set_diet_filter()
        elif choice == "2":
            _set_cuisine_filter()
        elif choice == "3":
            _set_difficulty_filter()
        elif choice == "4":
            ACTIVE_FILTERS["diet"]        = None
            ACTIVE_FILTERS["non_veg_sub"] = []
            ACTIVE_FILTERS["cuisines"]    = []
            ACTIVE_FILTERS["difficulty"]  = None
            print("\n   [i] All filters cleared.")
            input("   Press Enter...")
        elif choice == "5":
            break

def _set_diet_filter():
    print("\n   [1] Veg   [2] Non-Veg   [3] Egg   [4] Any (clear)")
    c = input("   Select: ").strip()
    if c == "1":
        ACTIVE_FILTERS["diet"]        = "Veg"
        ACTIVE_FILTERS["non_veg_sub"] = []
    elif c == "2":
        ACTIVE_FILTERS["diet"] = "Non-Veg"
        options = "  ".join(f"[{i+1}] {m}" for i, m in enumerate(ALL_MEAT_CATEGORIES))
        print(f"   Meat categories: {options}")
        raw = input("   Pick (e.g. 1,3) or Enter for all: ").strip()
        if raw:
            subs = []
            for x in raw.split(","):
                x = x.strip()
                if x.isdigit() and 1 <= int(x) <= len(ALL_MEAT_CATEGORIES):
                    subs.append(ALL_MEAT_CATEGORIES[int(x) - 1])
            ACTIVE_FILTERS["non_veg_sub"] = subs
        else:
            ACTIVE_FILTERS["non_veg_sub"] = list(ALL_MEAT_CATEGORIES)
    elif c == "3":
        ACTIVE_FILTERS["diet"]        = "Egg"
        ACTIVE_FILTERS["non_veg_sub"] = []
    elif c == "4":
        ACTIVE_FILTERS["diet"]        = None
        ACTIVE_FILTERS["non_veg_sub"] = []

def _set_cuisine_filter():
    areas = get_all_areas()
    print("\n   Available cuisines:")
    for i, a in enumerate(areas, 1):
        print(f"   [{i:>2}] {a}")
    raw = input("\n   Select numbers (e.g. 1,3) or Enter to clear: ").strip()
    if not raw:
        ACTIVE_FILTERS["cuisines"] = []
        return
    selected = []
    for x in raw.split(","):
        x = x.strip()
        if x.isdigit() and 1 <= int(x) <= len(areas):
            selected.append(areas[int(x) - 1])
    ACTIVE_FILTERS["cuisines"] = selected

def _set_difficulty_filter():
    print("\n   [1] Easy   [2] Medium   [3] Hard   [4] Any (clear)")
    mapping = {"1": "Easy", "2": "Medium", "3": "Hard", "4": None}
    c = input("   Select: ").strip()
    ACTIVE_FILTERS["difficulty"] = mapping.get(c, ACTIVE_FILTERS["difficulty"])


# ===========================================================================
# SECTION 6 - PANTRY MANAGEMENT
# ===========================================================================

def manage_pantry():
    """Interactive pantry inventory menu."""
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        pantry = load_pantry()
        print("===========================================================================")
        print("   PANTRY INVENTORY")
        print("===========================================================================")

        if pantry:
            print(f"\n   {'Ingredient':<28} {'Quantity':>10} {'Unit':<10}\n")
            # LO7: traverse pantry, display each item
            for name, data in sorted(pantry.items()):
                if isinstance(data, dict):
                    qty = data.get("qty", 0)
                    unit = data.get("unit", "")
                else:
                    qty = data
                    unit = ""
                display_qty = int(qty) if qty == int(qty) else qty
                print(f"   {name.title():<28} {display_qty:>10} {unit:<10}")
        else:
            print("\n   [i] Your pantry is empty.")

        print("\n---------------------------------------------------------------------------")
        print("   [1] Add / Update Item   [2] Remove Item   [3] Clear All   [4] Back")
        print("---------------------------------------------------------------------------")
        choice = input("   Select: ").strip()

        if choice == "1":
            _add_pantry_item(pantry)
        elif choice == "2":
            _remove_pantry_item(pantry)
        elif choice == "3":
            confirm = input("   Clear ALL pantry items? (y/n): ").strip().lower()
            if confirm == "y":
                save_pantry({})
                print("   [i] Pantry cleared.")
                input("   Press Enter...")
        elif choice == "4":
            break

def _add_pantry_item(pantry):
    name = input("   Ingredient name: ").strip().lower()
    if not name:
        return
    try:
        qty = float(input(f"   Quantity of '{name}': ").strip())
        unit = input(f"   Unit of '{name}': ").strip()
        pantry[name] = {"qty": qty, "unit": unit}
        save_pantry(pantry)
        print(f"   [i] {name.title()} set to {qty} {unit}.")
    except ValueError:
        print("   [!] Please enter a valid number.")
    input("   Press Enter...")

def _remove_pantry_item(pantry):
    name = input("   Ingredient to remove: ").strip().lower()
    if name in pantry:
        del pantry[name]
        save_pantry(pantry)
        print(f"   [i] {name.title()} removed.")
    else:
        print(f"   [!] '{name}' not found in pantry.")
    input("   Press Enter...")


# ===========================================================================
# SECTION 7 - RECIPE SEARCH
# ===========================================================================

def search_recipes():
    """Score and display recipes matching the user's pantry or custom list."""
    global _last_search_results

    os.system("cls" if os.name == "nt" else "clear")
    print("===========================================================================")
    print("   SEARCH RECIPES")
    print("===========================================================================")
    show_active_filters()
    print("---------------------------------------------------------------------------")
    print("   [1] Search using my Pantry")
    print("   [2] Search with a custom ingredient list")
    print("---------------------------------------------------------------------------")
    mode = input("   Select: ").strip()

    if mode == "1":
        pantry = load_pantry()
        if not pantry:
            print("\n   [!] Pantry is empty. Add ingredients first (Option 3 on Main Menu).")
            input("   Press Enter...")
            return
        pantry_names = set(pantry.keys())
        print(f"\n   [i] Searching with {len(pantry_names)} pantry item(s)...\n")
    elif mode == "2":
        raw = input("\n   Enter ingredients (comma-separated): ").strip()
        if not raw:
            return
        pantry_names = {item.strip().lower() for item in raw.split(",") if item.strip()}
        pantry       = {name: {"qty": 999.0, "unit": ""} for name in pantry_names}   # dummy quantities
        print(f"\n   [i] Searching with {len(pantry_names)} ingredient(s)...\n")
    else:
        return

    recipes = load_recipes()
    results = []

    # LO7: traverse entire recipe list, score each one
    for recipe in recipes:
        if not is_recipe_allowed(recipe):
            continue
        score, matched, missing = score_recipe(recipe, pantry_names)
        if matched:          # only include recipes with at least one match
            results.append({
                "recipe":     recipe,
                "score":      score,
                "matched":    matched,
                "missing":    missing,
                "difficulty": calculate_difficulty(recipe),
            })

    # Sort by score descending (LO7: sort/traverse)
    results.sort(key=lambda r: r["score"], reverse=True)
    _last_search_results = results

    if not results:
        print("   [!] No recipes matched your ingredients and current filters.")
        input("   Press Enter...")
        return

    print(f"   [i] {len(results)} recipe(s) found:\n")
    _display_search_results(results)

    # Post-search action menu
    while True:
        print("   [1] Scale a Recipe   [2] Log as Cooked   [3] Add to Meal Plan   [4] Back")
        action = input("   Select: ").strip()

        if action == "1":
            num = input("   Recipe number: ").strip()
            if num.isdigit() and 1 <= int(num) <= len(results):
                scale_recipe_display(results[int(num) - 1]["recipe"])
        elif action == "2":
            num = input("   Recipe number: ").strip()
            if num.isdigit() and 1 <= int(num) <= len(results):
                log_cooked(results[int(num) - 1]["recipe"], pantry)
        elif action == "3":
            num = input("   Recipe number: ").strip()
            if num.isdigit() and 1 <= int(num) <= len(results):
                _add_to_meal_plan(results[int(num) - 1]["recipe"])
        elif action == "4":
            break

def _display_search_results(results):
    """Render scored recipe cards to the terminal."""
    for i, entry in enumerate(results, 1):
        recipe   = entry["recipe"]
        score    = entry["score"]
        matched  = entry["matched"]
        missing  = entry["missing"]
        diff     = entry["difficulty"]
        name     = recipe.get("name", "Untitled")
        area     = recipe.get("area", "")
        cat      = recipe.get("category", "")
        servings = recipe.get("servings", "?")

        # ASCII progress bar representing match score
        filled = int(score / 10)
        bar    = "[" + "#" * filled + "." * (10 - filled) + "]"
        
        ing_map = {ing["name"].lower(): ing for ing in recipe.get("ingredients", [])}

        print(f"   {'─' * 62}")
        print(f"   #{i}  {name.upper()}  ({area}, {cat})")
        print(f"       Score: {bar} {score:.1f}/100   Difficulty: {diff}   Serves: {servings}")
        print()

        if matched:
            matched_strs = []
            for m in matched:
                if m in ing_map:
                    amt = ing_map[m]["amount"]
                    u = ing_map[m].get("unit", "")
                    disp = int(amt) if amt == int(amt) else amt
                    matched_strs.append(f"{m} ({disp} {u})")
                else:
                    matched_strs.append(m)
            print(f"       [+] You have ({len(matched)}): {', '.join(matched_strs)}")

        if missing:
            print(f"       [-] Still need ({len(missing)}):")
            for m in missing:
                if m in ing_map:
                    amt = ing_map[m]["amount"]
                    u = ing_map[m].get("unit", "")
                    disp = int(amt) if amt == int(amt) else amt
                    m_str = f"{m} ({disp} {u})"
                else:
                    m_str = m
                subs = resolve_substitutions(m)
                if subs:
                    # Show first (most direct) substitute
                    print(f"           - {m_str}  ->  sub: {subs[0]}")
                else:
                    print(f"           - {m_str}")
        else:
            print("       [*] You have EVERYTHING for this recipe!")
        print()

    print(f"   {'═' * 62}\n")


# ===========================================================================
# SECTION 8 - ADD YOUR OWN RECIPE
# ===========================================================================

def add_recipe():
    """Interactive form to add a new recipe to the local database."""
    os.system("cls" if os.name == "nt" else "clear")
    print("===========================================================================")
    print("   ADD YOUR OWN RECIPE")
    print("===========================================================================\n")

    name = input("   Recipe name: ").strip()
    if not name:
        print("   [!] Name cannot be empty.")
        input("   Press Enter...")
        return

    category = input("   Category (e.g. Chicken, Vegetarian, Pasta): ").strip().title()
    area     = input("   Cuisine / Area (e.g. Italian, Indian): ").strip().title()

    servings_raw = input("   Servings (default 4): ").strip()
    servings     = int(servings_raw) if servings_raw.isdigit() and int(servings_raw) > 0 else 4

    print("\n   Add ingredients one by one. Leave name blank when finished.")
    ingredients = []
    while True:
        ing_name = input("   Ingredient (blank to finish): ").strip().lower()
        if not ing_name:
            break
        try:
            amount = float(input(f"   Amount for '{ing_name}': ").strip())
        except ValueError:
            amount = 1.0
        unit = input(f"   Unit (e.g. g, tbsp, whole): ").strip()
        ingredients.append({"name": ing_name, "amount": amount, "unit": unit})

    if not ingredients:
        print("   [!] A recipe needs at least one ingredient.")
        input("   Press Enter...")
        return

    recipes = load_recipes()
    new_id  = f"UR{len(recipes) + 1:03d}"
    new_recipe = {
        "id":          new_id,
        "name":        name,
        "category":    category,
        "area":        area,
        "servings":    servings,
        "ingredients": ingredients,
    }

    diff = calculate_difficulty(new_recipe)
    recipes.append(new_recipe)
    save_recipes(recipes)

    print(f"\n   [i] '{name}' saved!  Auto-rated difficulty: {diff}")
    input("   Press Enter...")


# ===========================================================================
# SECTION 9 - MANAGE SAVED RECIPES
# ===========================================================================

def manage_saved_recipes():
    """View all recipes; delete by number or clear all. Allow viewing and editing recipes."""
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("===========================================================================")
        print("   MANAGE SAVED RECIPES")
        print("===========================================================================\n")
        recipes = load_recipes()

        if not recipes:
            print("   [i] No recipes in database.")
            input("   Press Enter...")
            return

        # LO7: traverse and display with index
        for i, r in enumerate(recipes, 1):
            diff = calculate_difficulty(r)
            name = r.get("name", "Untitled")
            area = r.get("area", "?")
            cat  = r.get("category", "?")
            print(f"   [{i:>2}]  {name:<35} ({area}, {cat})  [{diff}]")

        print("\n---------------------------------------------------------------------------")
        print("   [N] Delete recipe #N   [C] Clear all   [V #] View recipe #   [E #] Edit recipe #   [B] Back")
        print("---------------------------------------------------------------------------")
        choice = input("   Select: ").strip().upper()

        if choice == "B":
            break
        elif choice == "C":
            if input("   Clear ALL recipes? (y/n): ").lower() == "y":
                save_recipes([])
                print("   [i] All recipes deleted.")
                input("   Press Enter...")
        elif choice.startswith("V "):
            idx_str = choice[2:].strip()
            if idx_str.isdigit():
                idx = int(idx_str) - 1
                if 0 <= idx < len(recipes):
                    _view_recipe(recipes[idx])
        elif choice.startswith("E "):
            idx_str = choice[2:].strip()
            if idx_str.isdigit():
                idx = int(idx_str) - 1
                if 0 <= idx < len(recipes):
                    _edit_recipe(recipes, idx)
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(recipes):
                deleted = recipes.pop(idx)
                save_recipes(recipes)
                print(f"   [i] Deleted '{deleted.get('name')}'.")
                input("   Press Enter...")

def _view_recipe(recipe):
    os.system("cls" if os.name == "nt" else "clear")
    print("===========================================================================")
    print(f"   VIEW RECIPE: {recipe.get('name', 'Untitled').upper()}")
    print("===========================================================================\n")
    print(f"   Category  : {recipe.get('category', '?')}")
    print(f"   Cuisine   : {recipe.get('area', '?')}")
    print(f"   Servings  : {recipe.get('servings', '?')}")
    print(f"   Difficulty: {calculate_difficulty(recipe)}\n")
    print("   Ingredients:")
    for ing in recipe.get("ingredients", []):
        amt = int(ing['amount']) if ing['amount'] == int(ing['amount']) else ing['amount']
        print(f"     - {ing.get('name').title():<20} {amt} {ing.get('unit')}")
    print("\n---------------------------------------------------------------------------")
    input("   Press Enter to return...")

def _edit_recipe(recipes, idx):
    recipe = recipes[idx]
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("===========================================================================")
        print(f"   EDIT RECIPE: {recipe.get('name', 'Untitled').upper()}")
        print("===========================================================================\n")
        print(f"   [1] Name       : {recipe.get('name')}")
        print(f"   [2] Category   : {recipe.get('category')}")
        print(f"   [3] Cuisine    : {recipe.get('area')}")
        print(f"   [4] Servings   : {recipe.get('servings')}")
        print(f"   [5] Ingredients: ({len(recipe.get('ingredients', []))} items)")
        print("   [6] Save and Return")
        print("---------------------------------------------------------------------------")
        c = input("   Select what to edit: ").strip()

        if c == "1":
            new_name = input(f"   New Name (was {recipe.get('name')}): ").strip()
            if new_name: recipe["name"] = new_name
        elif c == "2":
            new_cat = input(f"   New Category (was {recipe.get('category')}): ").strip().title()
            if new_cat: recipe["category"] = new_cat
        elif c == "3":
            new_area = input(f"   New Cuisine (was {recipe.get('area')}): ").strip().title()
            if new_area: recipe["area"] = new_area
        elif c == "4":
            new_servings = input(f"   New Servings (was {recipe.get('servings')}): ").strip()
            if new_servings.isdigit() and int(new_servings) > 0:
                recipe["servings"] = int(new_servings)
        elif c == "5":
            _edit_recipe_ingredients(recipe)
        elif c == "6":
            recipes[idx] = recipe
            save_recipes(recipes)
            print("   [i] Recipe saved.")
            input("   Press Enter...")
            break

def _edit_recipe_ingredients(recipe):
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("   EDIT INGREDIENTS")
        print("   " + "-"*50)
        ings = recipe.get("ingredients", [])
        for i, ing in enumerate(ings, 1):
            amt = int(ing['amount']) if ing['amount'] == int(ing['amount']) else ing['amount']
            print(f"   [{i}] {ing.get('name').title():<20} {amt} {ing.get('unit')}")
        print("   " + "-"*50)
        print("   [A] Add new   [D #] Delete #   [E #] Edit #   [B] Back")
        c = input("   Select: ").strip().upper()
        if c == "B":
            break
        elif c == "A":
            name = input("   Ingredient name: ").strip().lower()
            if name:
                try:
                    amt = float(input(f"   Amount for '{name}': ").strip())
                    unit = input("   Unit: ").strip()
                    ings.append({"name": name, "amount": amt, "unit": unit})
                    recipe["ingredients"] = ings
                except ValueError:
                    pass
        elif c.startswith("D "):
            idx_str = c[2:].strip()
            if idx_str.isdigit() and 1 <= int(idx_str) <= len(ings):
                ings.pop(int(idx_str) - 1)
                recipe["ingredients"] = ings
        elif c.startswith("E "):
            idx_str = c[2:].strip()
            if idx_str.isdigit() and 1 <= int(idx_str) <= len(ings):
                idx = int(idx_str) - 1
                ing = ings[idx]
                print(f"   Editing: {ing['name']} ({ing['amount']} {ing['unit']})")
                new_name = input("   New name (Enter to keep): ").strip().lower()
                new_amt = input("   New amount (Enter to keep): ").strip()
                new_unit = input("   New unit (Enter to keep): ").strip()
                if new_name: ing["name"] = new_name
                if new_amt: 
                    try: ing["amount"] = float(new_amt)
                    except ValueError: pass
                if new_unit: ing["unit"] = new_unit
                ings[idx] = ing
                recipe["ingredients"] = ings


# ===========================================================================
# SECTION 10 - SERVING SIZE SCALER
# ===========================================================================

def scale_recipe_display(recipe):
    """
    Ask the user how many servings they need and print scaled ingredient amounts.
    All amounts are multiplied by (target / base) factor.
    """
    base_servings = recipe.get("servings", 4)
    name          = recipe.get("name", "Untitled")
    ingredients   = recipe.get("ingredients", [])

    print(f"\n   Scaling: {name}  (base serves {base_servings})")
    raw = input("   How many servings do you want? ").strip()

    try:
        target = float(raw)
        if target <= 0:
            raise ValueError("Servings must be positive")
    except ValueError:
        print("   [!] Please enter a positive number.")
        input("   Press Enter...")
        return

    factor = target / base_servings
    print(f"\n   Ingredients for {target} serving(s)  (scaled x{round(factor, 2)}):\n")

    # LO7: traverse each ingredient, apply arithmetic
    for ing in ingredients:
        scaled = round(ing["amount"] * factor, 2)
        unit   = ing.get("unit", "")
        # Display as int when result is whole number
        display = int(scaled) if scaled == int(scaled) else scaled
        print(f"       {ing['name'].title():<28}  {display} {unit}")

    input("\n   Press Enter...")


# ===========================================================================
# SECTION 11 - MEAL PLANNER
# ===========================================================================

def meal_planner():
    """Interactive multi-slot daywise meal planner."""
    target_date = datetime.now().strftime("%Y-%m-%d")
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        plan_db = load_meal_plan()
        day_plan = plan_db.get(target_date, {"Breakfast": None, "Lunch": None, "Dinner": None, "Snack": None})
        
        print("===========================================================================")
        print(f"   MEAL PLANNER - {target_date}")
        print("===========================================================================\n")

        # Display current plan
        for slot in ["Breakfast", "Lunch", "Dinner", "Snack"]:
            recipe = day_plan.get(slot)
            entry = recipe.get("name", "-") if recipe else "- (empty)"
            print(f"   {slot:<12}: {entry}")

        print("\n---------------------------------------------------------------------------")
        print("   [D] Change Date")
        print("   [1] Set a meal slot for this date")
        print("   [2] Check plan feasibility for this date")
        print("   [3] View aggregated shopping list for this date")
        print("   [4] Clear meal plan for this date")
        print("   [5] Back")
        print("---------------------------------------------------------------------------")
        choice = input("   Select: ").strip().upper()

        if choice == "D":
            new_date = input(f"   Enter Date (YYYY-MM-DD) [default {target_date}]: ").strip()
            if new_date:
                target_date = new_date
        elif choice == "1":
            _set_meal_slot(target_date)
        elif choice == "2":
            _check_plan_feasibility(target_date)
        elif choice == "3":
            _aggregated_shopping_list(target_date)
        elif choice == "4":
            plan_db[target_date] = {"Breakfast": None, "Lunch": None, "Dinner": None, "Snack": None}
            save_meal_plan(plan_db)
            print("   [i] Meal plan cleared for this date.")
            input("   Press Enter...")
        elif choice == "5":
            break

def _set_meal_slot(target_date):
    """Pick a slot and assign a recipe for a specific date."""
    plan_db = load_meal_plan()
    day_plan = plan_db.get(target_date, {"Breakfast": None, "Lunch": None, "Dinner": None, "Snack": None})
    slots = ["Breakfast", "Lunch", "Dinner", "Snack"]
    print("\n   Which slot?")
    for i, slot in enumerate(slots, 1):
        current = day_plan[slot].get("name", "empty") if day_plan.get(slot) else "empty"
        print(f"   [{i}] {slot} ({current})")

    c = input("   Select: ").strip()
    if not c.isdigit() or not (1 <= int(c) <= len(slots)):
        return

    slot    = slots[int(c) - 1]
    recipes = load_recipes()
    print(f"\n   Choose a recipe for {slot}:")
    for i, r in enumerate(recipes, 1):
        diff = calculate_difficulty(r)
        print(f"   [{i:>2}] {r.get('name'):<35} [{diff}]")

    rc = input("   Select: ").strip()
    if rc.isdigit() and 1 <= int(rc) <= len(recipes):
        day_plan[slot] = recipes[int(rc) - 1]
        plan_db[target_date] = day_plan
        save_meal_plan(plan_db)
        print(f"   [i] {slot} -> '{day_plan[slot]['name']}'.")
    input("   Press Enter...")

def _add_to_meal_plan(recipe):
    """Quickly assign a recipe from search results to an empty meal slot."""
    target_date = input("   Enter Date (YYYY-MM-DD) [default today]: ").strip()
    if not target_date:
        target_date = datetime.now().strftime("%Y-%m-%d")
        
    plan_db = load_meal_plan()
    day_plan = plan_db.get(target_date, {"Breakfast": None, "Lunch": None, "Dinner": None, "Snack": None})
    
    empty_slots = [s for s in ["Breakfast", "Lunch", "Dinner", "Snack"] if day_plan.get(s) is None]
    if not empty_slots:
        print("   [!] All meal slots are taken for this date. Clear the plan first.")
        input("   Press Enter...")
        return
    print("\n   Add to which slot?")
    for i, slot in enumerate(empty_slots, 1):
        print(f"   [{i}] {slot}")
    c = input("   Select: ").strip()
    if c.isdigit() and 1 <= int(c) <= len(empty_slots):
        slot = empty_slots[int(c) - 1]
        day_plan[slot] = recipe
        plan_db[target_date] = day_plan
        save_meal_plan(plan_db)
        print(f"   [i] '{recipe['name']}' added to {slot} on {target_date}.")
    input("   Press Enter...")

def _check_plan_feasibility(target_date):
    """
    Kick off the recursive feasibility check against the current pantry.
    Prints a per-recipe verdict then an overall summary.
    """
    plan_db = load_meal_plan()
    day_plan = plan_db.get(target_date, {})
    plan_recipes = [r for r in day_plan.values() if r is not None]
    if not plan_recipes:
        print(f"\n   [!] No meals planned yet for {target_date}.")
        input("   Press Enter...")
        return

    pantry = load_pantry()
    print(f"\n   Checking meal plan for {target_date} against pantry...\n")
    feasible = _recursive_feasibility_check(plan_recipes, 0, dict(pantry))

    print()
    if feasible:
        print("   [OK] Your pantry CAN support the full meal plan.")
    else:
        print("   [!!] Your pantry CANNOT fully support this plan.")
        print("        Use 'View aggregated shopping list' to see what's missing.")
    input("\n   Press Enter...")

def _recursive_feasibility_check(recipes, index, pantry_snapshot):
    """
    Recursively verify each recipe in the plan against a running pantry snapshot.

    Base case : index >= len(recipes)  -> all meals checked -> return True
    Recursive : check current recipe, deduct its ingredients, recurse on index + 1

    A copy of the pantry is passed at each level so deductions do not bleed
    across sibling calls (important if this is extended to backtrack later).
    """
    if index >= len(recipes):
        return True                         # base case: all recipes feasible

    recipe      = recipes[index]
    name        = recipe.get("name", "?")
    ingredients = recipe.get("ingredients", [])
    can_make    = True

    # LO7: traverse ingredient list, check quantities
    for ing in ingredients:
        ing_name = ing["name"].lower()
        required = ing["amount"]
        unit     = ing.get("unit", "")
        
        p_val = pantry_snapshot.get(ing_name, 0)
        have = p_val.get("qty", 0) if isinstance(p_val, dict) else p_val
        have_unit = p_val.get("unit", "") if isinstance(p_val, dict) else ""
        if not have_unit: have_unit = unit

        if have < required:
            display_have = int(have) if have == int(have) else have
            display_req = int(required) if required == int(required) else required
            print(f"   [!] {name}: need {display_req} {unit} '{ing_name}', pantry has {display_have} {have_unit}")
            can_make = False

    # Deduct from a copy so the snapshot stays consistent across the plan
    new_snapshot = {}
    for k, v in pantry_snapshot.items():
        if isinstance(v, dict):
            new_snapshot[k] = {"qty": v["qty"], "unit": v.get("unit", "")}
        else:
            new_snapshot[k] = {"qty": v, "unit": ""}
            
    for ing in ingredients:
        ing_name = ing["name"].lower()
        if ing_name in new_snapshot:
            new_snapshot[ing_name]["qty"] -= ing["amount"]
        else:
            new_snapshot[ing_name] = {"qty": -ing["amount"], "unit": ing.get("unit", "")}

    if can_make:
        print(f"   [OK] {name}")
        
    rest_can_make = _recursive_feasibility_check(recipes, index + 1, new_snapshot)
    return can_make and rest_can_make

def _aggregated_shopping_list(target_date):
    """
    Aggregate all ingredients missing from the pantry across every planned meal.
    Identical ingredients from different recipes are summed together (LO7).
    """
    plan_db = load_meal_plan()
    day_plan = plan_db.get(target_date, {})
    plan_recipes = [r for r in day_plan.values() if r is not None]
    if not plan_recipes:
        print(f"\n   [!] No meals planned yet for {target_date}.")
        input("   Press Enter...")
        return

    pantry_names = set(load_pantry().keys())

    # LO7: summation - accumulate needed quantities across all planned recipes
    needed = {}
    for recipe in plan_recipes:
        for ing in recipe.get("ingredients", []):
            ing_name = ing["name"].lower()
            amount   = ing["amount"]
            unit     = ing.get("unit", "")
            if ing_name not in pantry_names:
                if ing_name not in needed:
                    needed[ing_name] = {"qty": 0, "unit": unit}
                needed[ing_name]["qty"] += amount

    print(f"\n   AGGREGATED SHOPPING LIST FOR {target_date}")
    print("   " + "─" * 46)
    if needed:
        for ing_name, data in sorted(needed.items()):
            total = data["qty"]
            unit = data["unit"]
            display = int(total) if total == int(total) else round(total, 2)
            subs    = resolve_substitutions(ing_name)
            sub_txt = f"  (sub: {subs[0]})" if subs else ""
            print(f"   [ ] {ing_name.title():<26} x {display} {unit}{sub_txt}")
    else:
        print("   [*] Your pantry covers everything in the plan!")
    print("   " + "─" * 46)
    input("\n   Press Enter...")


# ===========================================================================
# SECTION 12 - COOK HISTORY  (LO11: file I/O with datetime)
# ===========================================================================

def log_cooked(recipe, pantry):
    """
    Log a cooked recipe: write entry to history file, deduct from pantry.
    Ingredient amounts are scaled to the number of servings actually cooked.
    """
    name = recipe.get("name", "Untitled")
    base = recipe.get("servings", 4)

    raw_date = input("   Date cooked (YYYY-MM-DD) [default today]: ").strip()
    if not raw_date:
        raw_date = datetime.now().strftime("%Y-%m-%d")
        
    print("   [1] Breakfast  [2] Lunch  [3] Dinner  [4] Snack")
    s_choice = input("   Slot: ").strip()
    slot_map = {"1": "Breakfast", "2": "Lunch", "3": "Dinner", "4": "Snack"}
    slot = slot_map.get(s_choice, "Unknown")

    raw = input(f"\n   Servings cooked (base is {base}): ").strip()
    try:
        cooked = float(raw) if raw else float(base)
    except ValueError:
        cooked = float(base)

    factor = cooked / base

    # Deduct scaled ingredients from pantry
    for ing in recipe.get("ingredients", []):
        ing_name        = ing["name"].lower()
        used            = round(ing["amount"] * factor, 2)
        p_val = pantry.get(ing_name)
        if isinstance(p_val, dict):
            pantry[ing_name]["qty"] = max(0.0, p_val["qty"] - used)
        elif p_val is not None:
            pantry[ing_name] = max(0.0, p_val - used)
    save_pantry(pantry)

    # Append timestamped entry to history
    history = load_history()
    history.append({
        "recipe":   name,
        "servings": cooked,
        "date":     raw_date,
        "slot":     slot,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    save_history(history)

    print(f"\n   [i] '{name}' logged for {slot} on {raw_date}. Pantry updated.")
    input("   Press Enter...")

def view_cook_history():
    """Display the cook history log with summary statistics. Allow edit and delete."""
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("===========================================================================")
        print("   COOK HISTORY")
        print("===========================================================================\n")
        history = load_history()

        if not history:
            print("   [i] No history yet. Cook a recipe to start logging!")
            input("   Press Enter...")
            break
        
        # LO7: count frequency of each recipe
        counts = {}
        for entry in history:
            r         = entry.get("recipe", "Unknown")
            counts[r] = counts.get(r, 0) + 1

        # LO7: maximum
        most_cooked = max(counts, key=counts.get) if counts else "N/A"

        print(f"   Total meals logged : {len(history)}")
        print(f"   Favourite recipe   : {most_cooked} ({counts.get(most_cooked, 0)}x)\n")
        print(f"   {'#':<4} {'Date':<12} {'Slot':<10} {'Recipe':<30} {'Servings':>8}")
        print("   " + "─" * 68)

        # LO7: traverse history, display each entry
        for i, entry in enumerate(history, 1):
            date = entry.get('date', entry.get('timestamp', '?').split(' ')[0])
            slot = entry.get('slot', 'Unknown')
            rec  = entry.get('recipe', '?')
            serv = entry.get('servings', '?')
            print(f"   {i:<4} {date:<12} {slot:<10} {rec:<30} {serv:>8}")

        print("\n---------------------------------------------------------------------------")
        print("   [N] Delete entry #N   [E #] Edit entry #   [B] Back")
        print("---------------------------------------------------------------------------")
        choice = input("   Select: ").strip().upper()

        if choice == "B":
            break
        elif choice.startswith("E "):
            idx_str = choice[2:].strip()
            if idx_str.isdigit():
                idx = int(idx_str) - 1
                if 0 <= idx < len(history):
                    _edit_history_entry(history, idx)
        elif choice.isdigit():
            idx = int(choice) - 1
            if 0 <= idx < len(history):
                deleted = history.pop(idx)
                save_history(history)
                print(f"   [i] Deleted '{deleted.get('recipe')}' log.")
                input("   Press Enter...")

def _edit_history_entry(history, idx):
    entry = history[idx]
    while True:
        os.system("cls" if os.name == "nt" else "clear")
        print("===========================================================================")
        print(f"   EDIT HISTORY ENTRY: {entry.get('recipe')}")
        print("===========================================================================\n")
        print(f"   [1] Date     : {entry.get('date', entry.get('timestamp', '?').split(' ')[0])}")
        print(f"   [2] Slot     : {entry.get('slot', 'Unknown')}")
        print(f"   [3] Servings : {entry.get('servings')}")
        print("   [4] Save and Return")
        print("---------------------------------------------------------------------------")
        c = input("   Select what to edit: ").strip()

        if c == "1":
            new_date = input(f"   New Date (YYYY-MM-DD) (was {entry.get('date', '')}): ").strip()
            if new_date: entry["date"] = new_date
        elif c == "2":
            print("   [1] Breakfast  [2] Lunch  [3] Dinner  [4] Snack")
            s_choice = input(f"   New Slot (was {entry.get('slot', 'Unknown')}): ").strip()
            slot_map = {"1": "Breakfast", "2": "Lunch", "3": "Dinner", "4": "Snack"}
            if s_choice in slot_map:
                entry["slot"] = slot_map[s_choice]
        elif c == "3":
            new_servings = input(f"   New Servings (was {entry.get('servings')}): ").strip()
            if new_servings:
                try:
                    entry["servings"] = float(new_servings)
                except ValueError:
                    pass
        elif c == "4":
            history[idx] = entry
            save_history(history)
            print("   [i] History entry saved.")
            input("   Press Enter...")
            break


# ===========================================================================
# SECTION 13 - ANALYTICS DASHBOARD
# ===========================================================================

def show_analytics():
    """
    Crunch the recipe database and pantry to surface useful statistics.
    Demonstrates LO7: traversal, counting, summation, max, min.
    """
    os.system("cls" if os.name == "nt" else "clear")
    print("===========================================================================")
    print("   ANALYTICS DASHBOARD")
    print("===========================================================================\n")

    recipes = load_recipes()
    pantry  = load_pantry()
    history = load_history()

    if not recipes:
        print("   [i] No recipes in database.")
        input("   Press Enter...")
        return

    total = len(recipes)

    # --- Ingredient frequency: LO7 counting via traversal ---
    freq = {}
    for recipe in recipes:
        for ing in recipe.get("ingredients", []):
            name      = ing["name"].lower()
            freq[name] = freq.get(name, 0) + 1

    top_ing       = max(freq, key=freq.get) if freq else "N/A"
    top_ing_count = freq.get(top_ing, 0)

    # --- Difficulty distribution: LO7 counting ---
    diff_counts = {"Easy": 0, "Medium": 0, "Hard": 0}
    for recipe in recipes:
        diff_counts[calculate_difficulty(recipe)] += 1

    # --- Average ingredients per recipe: LO7 summation ---
    total_ings  = sum(len(r.get("ingredients", [])) for r in recipes)
    avg_ings    = round(total_ings / total, 1)

    # --- Pantry coverage: how many recipes are fully covered ---
    pantry_names  = set(pantry.keys())
    fully_covered = sum(
        1 for r in recipes
        if all(name in pantry_names for name in get_ingredient_names(r))
    )

    # --- Cuisine distribution: LO7 counting ---
    area_counts = {}
    for r in recipes:
        area            = r.get("area", "Unknown")
        area_counts[area] = area_counts.get(area, 0) + 1

    top_area       = max(area_counts, key=area_counts.get) if area_counts else "N/A"
    top_area_count = area_counts.get(top_area, 0)

    # --- LO7: max and min by ingredient count ---
    longest  = max(recipes, key=lambda r: len(r.get("ingredients", [])))
    shortest = min(recipes, key=lambda r: len(r.get("ingredients", [])))

    # ── Print report ──────────────────────────────────────────────────────
    print("   RECIPE DATABASE")
    print("   " + "─" * 52)
    print(f"   Total recipes           : {total}")
    print(f"   Easy / Medium / Hard    : {diff_counts['Easy']} / {diff_counts['Medium']} / {diff_counts['Hard']}")
    print(f"   Avg ingredients/recipe  : {avg_ings}")
    print(f"   Most complex recipe     : {longest.get('name')} ({len(longest.get('ingredients',[]))} items)")
    print(f"   Simplest recipe         : {shortest.get('name')} ({len(shortest.get('ingredients',[]))} items)")
    print(f"   Top cuisine             : {top_area} ({top_area_count} recipes)")
    print(f"   Most-used ingredient    : {top_ing.title()} (in {top_ing_count} recipes)")

    print()
    print("   PANTRY & COOKING")
    print("   " + "─" * 52)
    print(f"   Pantry items            : {len(pantry)}")
    print(f"   Recipes ready to cook   : {fully_covered}  (zero missing ingredients)")
    print(f"   Meals logged            : {len(history)}")

    # --- Difficulty bar chart ---
    print()
    print("   DIFFICULTY BREAKDOWN")
    print("   " + "─" * 52)
    for level in ["Easy", "Medium", "Hard"]:
        count = diff_counts[level]
        bar   = "█" * count
        print(f"   {level:<8} {bar} ({count})")

    # --- Cuisine bar chart ---
    print()
    print("   CUISINE DISTRIBUTION")
    print("   " + "─" * 52)
    for area, count in sorted(area_counts.items(), key=lambda x: x[1], reverse=True):
        bar = "█" * count
        print(f"   {area:<16} {bar} ({count})")

    print()
    input("   Press Enter...")


# ===========================================================================
# SECTION 14 - SHOPPING LIST EXPORT
# ===========================================================================

def export_shopping_list():
    """
    Write a shopping list to file based on the last recipe search.
    User can export a single recipe's missing items or a combined list.
    """
    os.system("cls" if os.name == "nt" else "clear")
    print("===========================================================================")
    print("   EXPORT SHOPPING LIST")
    print("===========================================================================\n")

    if not _last_search_results:
        print("   [!] No recent search. Please search for recipes first (Option 1).")
        input("   Press Enter...")
        return

    print("   Choose what to export:")
    for i, entry in enumerate(_last_search_results, 1):
        print(f"   [{i}] {entry['recipe'].get('name')}  (missing: {len(entry['missing'])})")
    print("   [A] Combined list for all results")
    print("---------------------------------------------------------------------------")
    choice = input("   Select: ").strip().upper()

    if choice == "A":
        # LO7: aggregate missing ingredients across all results
        combined = {}
        for entry in _last_search_results:
            recipe = entry["recipe"]
            ing_map = {i["name"].lower(): i for i in recipe.get("ingredients", [])}
            for m in entry["missing"]:
                if m in ing_map:
                    amt = ing_map[m]["amount"]
                    u = ing_map[m].get("unit", "")
                else:
                    amt = 1
                    u = ""
                if m not in combined:
                    combined[m] = {"qty": 0, "unit": u}
                combined[m]["qty"] += amt
                
        lines = ["COMBINED SHOPPING LIST - Recipe Remix", "=" * 52, ""]
        for name, data in sorted(combined.items()):
            subs     = resolve_substitutions(name)
            sub_text = f"  ->  Sub: {subs[0]}" if subs else ""
            qty = data["qty"]
            disp = int(qty) if qty == int(qty) else round(qty, 2)
            lines.append(f"  [ ] {name.title()} ({disp} {data['unit']}){sub_text}")
        lines += ["", "=" * 52, "Generated by Recipe Remix"]
        _write_shopping_list(lines)

    elif choice.isdigit() and 1 <= int(choice) <= len(_last_search_results):
        entry   = _last_search_results[int(choice) - 1]
        recipe  = entry["recipe"]
        missing = entry["missing"]
        lines   = [
            f"SHOPPING LIST - {recipe.get('name','?').upper()}",
            "=" * 52, "",
            f"  Serves    : {recipe.get('servings','?')}",
            f"  Difficulty: {calculate_difficulty(recipe)}", "",
            "  ITEMS TO BUY:", ""
        ]
        ing_map = {i["name"].lower(): i for i in recipe.get("ingredients", [])}
        for m in missing:
            if m in ing_map:
                amt = ing_map[m]["amount"]
                u = ing_map[m].get("unit", "")
                disp = int(amt) if amt == int(amt) else round(amt, 2)
                m_str = f"{m.title()} ({disp} {u})"
            else:
                m_str = m.title()
            subs     = resolve_substitutions(m)
            sub_text = f"  ->  Sub: {subs[0]}" if subs else ""
            lines.append(f"  [ ] {m_str}{sub_text}")
        lines += ["", "=" * 52, "Generated by Recipe Remix"]
        _write_shopping_list(lines)
    else:
        print("   [!] Invalid selection.")
        input("   Press Enter...")

def _write_shopping_list(lines):
    """Write list lines to the shopping list file and preview on screen."""
    content = "\n".join(lines)
    with open(SHOPPING_LIST_FILE, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"\n   [i] Saved to '{SHOPPING_LIST_FILE}'!\n")
    print(content)
    input("\n   Press Enter...")


# ===========================================================================
# SECTION 15 - MAIN MENU
# ===========================================================================

def main_menu():
    """Application entry point - main loop with numbered menu options."""
    initialise_recipes()

    while True:
        os.system("cls" if os.name == "nt" else "clear")
        recipes = load_recipes()
        pantry  = load_pantry()

        print(r"""===========================================================================
   ____           _               ____               _     
  |  _ \ ___  ___(_)_ __   ___   |  _ \ ___ _ __ ___(_)_  __
  | |_) / _ \/ __| | '_ \ / _ \  | |_) / _ \ '_ ` _ \ \ \/ /
  |  _ <  __/ (__| | |_) |  __/  |  _ <  __/ | | | | | >  < 
  |_| \_\___|\___|_| .__/ \___|  |_| \_\___|_| |_| |_|_/_/\_\
                   |_|                                       
                  Fridge-to-Feed Meal Helper
===========================================================================""")
        print(f"   Database: {len(recipes)} recipe(s)   |   Pantry: {len(pantry)} item(s)")
        show_active_filters()
        print("---------------------------------------------------------------------------")
        print("   [1]  Search Recipes")
        print("   [2]  Meal Planner")
        print("   [3]  Manage Pantry")
        print("   [4]  Add a Recipe")
        print("   [5]  Manage Saved Recipes")
        print("   [6]  Analytics Dashboard")
        print("   [7]  Cook History")
        print("   [8]  Export Shopping List")
        print("   [9]  Configure Filters")
        print("   [10] Exit")
        print("---------------------------------------------------------------------------")
        choice = input("   Select: ").strip()

        actions = {
            "1": search_recipes,
            "2": meal_planner,
            "3": manage_pantry,
            "4": add_recipe,
            "5": manage_saved_recipes,
            "6": show_analytics,
            "7": view_cook_history,
            "8": export_shopping_list,
            "9": configure_filters,
        }

        if choice in actions:
            actions[choice]()
        elif choice == "10":
            print("\n   [i] Thanks for using Recipe Remix. Goodbye!\n")
            sys.exit(0)
        else:
            print("\n   [!] Please enter a number between 1 and 10.")
            input("   Press Enter...")


# ===========================================================================
# SECTION 16 - TEST SUITE  (LO9)
# ===========================================================================
# Run with:  python recipe_remix.py --test

def run_tests():
    """
    A self-contained test suite for core algorithmic functions.
    Uses a simple assert_equal helper to report pass / fail clearly.
    Tests cover: scoring, difficulty, recursion, filters, data helpers.
    """
    print("=" * 60)
    print("  RECIPE REMIX - TEST SUITE")
    print("=" * 60)
    passed = 0
    failed = 0

    def assert_equal(description, actual, expected):
        nonlocal passed, failed
        if actual == expected:
            print(f"  [PASS]  {description}")
            passed += 1
        else:
            print(f"  [FAIL]  {description}")
            print(f"          Expected : {expected}")
            print(f"          Got      : {actual}")
            failed += 1

    def assert_true(description, value):
        assert_equal(description, bool(value), True)

    # ------------------------------------------------------------------
    # score_recipe - full match
    r1 = {"ingredients": [
        {"name": "eggs",   "amount": 2, "unit": "whole"},
        {"name": "butter", "amount": 1, "unit": "tbsp"},
    ]}
    score, matched, missing = score_recipe(r1, {"eggs", "butter"})
    assert_equal("Full match score is 100",        score,   100.0)
    assert_equal("Full match: matched count is 2", len(matched), 2)
    assert_equal("Full match: no missing items",   missing, [])

    # score_recipe - zero match
    score2, matched2, missing2 = score_recipe(r1, {"flour", "milk"})
    assert_equal("Zero match score is 0",          score2,   0.0)
    assert_equal("Zero match: matched list empty", matched2, [])
    assert_equal("Zero match: both items missing", len(missing2), 2)

    # score_recipe - partial match (1 of 2)
    score3, matched3, missing3 = score_recipe(r1, {"eggs"})
    assert_true("Partial match score between 0 and 100", 0 < score3 < 100)
    assert_equal("Partial match: 1 matched",  matched3, ["eggs"])
    assert_equal("Partial match: 1 missing",  missing3, ["butter"])

    # score_recipe - empty recipe
    score4, _, _ = score_recipe({"ingredients": []}, {"eggs"})
    assert_equal("Empty recipe scores 0", score4, 0.0)

    # ------------------------------------------------------------------
    # calculate_difficulty
    easy_r = {"ingredients": [
        {"name": "eggs",   "amount": 1, "unit": "whole"},
        {"name": "bread",  "amount": 2, "unit": "slices"},
        {"name": "butter", "amount": 1, "unit": "tbsp"},
    ]}
    assert_equal("3-ingredient recipe -> Easy", calculate_difficulty(easy_r), "Easy")

    med_r = {"ingredients": [{"name": f"item{i}", "amount": 1, "unit": "g"} for i in range(10)]}
    assert_equal("10-ingredient recipe -> Medium", calculate_difficulty(med_r), "Medium")

    hard_r = {"ingredients": [
        {"name": "saffron",  "amount": 1, "unit": "pinch"},   # rare
        {"name": "truffle",  "amount": 10, "unit": "g"},      # rare
        {"name": "gochujang","amount": 1,  "unit": "tbsp"},   # rare
        {"name": "eggs",     "amount": 2,  "unit": "whole"},
        {"name": "cream",    "amount": 100,"unit": "ml"},
    ]}
    assert_equal("Recipe with 3 rare ingredients -> Hard", calculate_difficulty(hard_r), "Hard")

    # ------------------------------------------------------------------
    # resolve_substitutions - recursion
    subs_butter = resolve_substitutions("butter")
    assert_true("Butter has at least one substitute",      len(subs_butter) > 0)
    assert_true("Margarine is a substitute for butter",    "margarine" in subs_butter)

    # Cycle test: chicken broth <-> vegetable stock should not infinite-loop
    subs_broth = resolve_substitutions("chicken broth")
    assert_true("Cyclic substitution resolves without error", isinstance(subs_broth, list))
    assert_true("vegetable stock is a sub for chicken broth", "vegetable stock" in subs_broth)

    # Unknown ingredient
    subs_unknown = resolve_substitutions("unicorn tears")
    assert_equal("Unknown ingredient returns empty list", subs_unknown, [])

    # ------------------------------------------------------------------
    # get_ingredient_names
    r_names = {"ingredients": [
        {"name": "Garlic", "amount": 2, "unit": "cloves"},
        {"name": "ONION",  "amount": 1, "unit": "whole"},
    ]}
    assert_equal("get_ingredient_names lowercases names",
                 get_ingredient_names(r_names), ["garlic", "onion"])

    # ------------------------------------------------------------------
    # is_recipe_allowed - filter logic
    original_filters = dict(ACTIVE_FILTERS)     # save state

    ACTIVE_FILTERS["diet"]       = "Veg"
    ACTIVE_FILTERS["cuisines"]   = []
    ACTIVE_FILTERS["difficulty"] = None
    assert_equal("Veg filter blocks Chicken category",
                 is_recipe_allowed({"category": "Chicken", "area": "Indian"}), False)
    assert_equal("Veg filter allows Vegetarian category",
                 is_recipe_allowed({"category": "Vegetarian", "area": "Italian"}), True)

    ACTIVE_FILTERS["diet"]     = None
    ACTIVE_FILTERS["cuisines"] = ["Italian"]
    assert_equal("Cuisine filter blocks non-Italian",
                 is_recipe_allowed({"category": "Pasta", "area": "French"}), False)
    assert_equal("Cuisine filter allows Italian",
                 is_recipe_allowed({"category": "Pasta", "area": "Italian"}), True)

    # Restore global filter state
    ACTIVE_FILTERS.update(original_filters)

    # ------------------------------------------------------------------
    print()
    print("=" * 60)
    print(f"  Results: {passed} passed  |  {failed} failed  |  {passed + failed} total")
    print("=" * 60)


# ===========================================================================
# ENTRY POINT
# ===========================================================================

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--test":
        run_tests()
    else:
        main_menu()