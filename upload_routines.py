import requests
import logging
import re

# Configure debug logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

API_KEY = "1117d191-0b95-4ada-862e-e753472c95cc"
BASE_URL = "https://api.hevyapp.com"

headers = {
    "api-key": API_KEY,
    "Content-Type": "application/json"
}

logger.debug(f"BASE_URL configured: {BASE_URL}")
logger.debug(f"API key header set")

# -------------------------------
# Create routine folder
# -------------------------------
def create_routine_folder(name):
    """Create a new routine folder"""
    logger.debug(f"Creating routine folder: '{name}'")
    payload = {
        "routine_folder": {
            "title": name
        }
    }
    logger.debug(f"POST /v1/routine_folders - Payload: {payload}")
    r = requests.post(f"{BASE_URL}/v1/routine_folders", json=payload, headers=headers)
    logger.debug(f"POST /v1/routine_folders - Status: {r.status_code}")
    logger.debug(f"POST /v1/routine_folders - Response: {r.text}")
    r.raise_for_status()
    result = r.json()
    # Response format: {"routine_folder": {"id": ..., "title": ..., ...}}
    folder_id = result["routine_folder"]["id"]
    logger.info(f"Routine folder created: '{name}' -> ID: {folder_id}")
    return folder_id

# -------------------------------
# Helper: parse rep_range string to object
# -------------------------------
def parse_rep_range(rep_range_str):
    """Convert rep_range string like '6-8' or '10' to {start, end} object"""
    logger.debug(f"Parsing rep_range: '{rep_range_str}'")
    if '-' in rep_range_str:
        parts = rep_range_str.split('-')
        result = {"start": int(parts[0]), "end": int(parts[1])}
    else:
        val = int(rep_range_str)
        result = {"start": val, "end": val}
    logger.debug(f"Parsed rep_range: {result}")
    return result


# -------------------------------
# Helper: get exercise template id by name
# -------------------------------
# Cache for exercise templates to avoid refetching
_exercise_template_cache = None

def get_all_exercise_templates():
    """Fetch and cache all exercise templates"""
    global _exercise_template_cache
    if _exercise_template_cache is not None:
        return _exercise_template_cache
    
    logger.info("Fetching all exercise templates from API...")
    page = 1
    all_templates = []
    while True:
        r = requests.get(f"{BASE_URL}/v1/exercise_templates", headers=headers, params={"page": page, "pageSize": 100})
        r.raise_for_status()
        data = r.json()
        templates = data.get("exercise_templates", [])
        all_templates.extend(templates)
        logger.debug(f"Page {page}: {len(templates)} templates")
        if len(templates) < 100:  # Last page
            break
        page += 1
        if page > 50:  # Safety limit
            break
    
    _exercise_template_cache = all_templates
    logger.info(f"Loaded {len(all_templates)} exercise templates")
    return all_templates


def get_exercise_template_id(name):
    """Get exercise template ID by name with flexible matching"""
    logger.debug(f"Looking for exercise template: '{name}'")
    
    all_templates = get_all_exercise_templates()
    
    # Strategy 1: Exact match (case-insensitive)
    for tmpl in all_templates:
        if tmpl["title"].lower() == name.lower():
            logger.debug(f"Exact match: '{name}' -> '{tmpl['title']}' (ID: {tmpl['id']})")
            return tmpl["id"]
    
    # Strategy 2: Normalize and match (handle "Barbell Bench Press" vs "Bench Press (Barbell)")
    name_lower = name.lower()
    for tmpl in all_templates:
        title_lower = tmpl["title"].lower()
        # Remove common suffixes and compare
        normalized_name = name_lower.replace(" (barbell)", "").replace(" (dumbbell)", "").replace(" (machine)", "")
        normalized_title = title_lower.replace(" (barbell)", "").replace(" (dumbbell)", "").replace(" (machine)", "")
        
        if normalized_name == normalized_title:
            logger.debug(f"Normalized match: '{name}' -> '{tmpl['title']}' (ID: {tmpl['id']})")
            return tmpl["id"]
    
    # Strategy 3: Word-based matching
    name_words = set(name_lower.split())
    for tmpl in all_templates:
        title_words = set(tmpl["title"].lower().split())
        # Check if most words match
        common_words = name_words & title_words
        if len(common_words) >= 2 and len(common_words) / max(len(name_words), len(title_words)) > 0.5:
            logger.debug(f"Word match: '{name}' -> '{tmpl['title']}' (ID: {tmpl['id']})")
            return tmpl["id"]
    
    # Strategy 4: Contains match
    for tmpl in all_templates:
        if name_lower in tmpl["title"].lower():
            logger.debug(f"Contains match: '{name}' -> '{tmpl['title']}' (ID: {tmpl['id']})")
            return tmpl["id"]
        if tmpl["title"].lower() in name_lower:
            logger.debug(f"Reverse contains match: '{name}' -> '{tmpl['title']}' (ID: {tmpl['id']})")
            return tmpl["id"]
    
    logger.error(f"Exercise template not found: '{name}'")
    logger.debug(f"Available templates: {[t['title'] for t in all_templates[:30]]}...")
    raise Exception(f"Exercise template not found: '{name}'")


# -------------------------------
# Create routine with all exercises
# -------------------------------
def create_routine(name, exercises_data, folder_id=None):
    logger.debug(f"Creating routine: '{name}' with {len(exercises_data)} exercises")
    
    exercises_payload = []
    for exercise_name, sets in exercises_data:
        logger.debug(f"  Processing exercise: '{exercise_name}' with {len(sets)} sets")
        exercise_template_id = get_exercise_template_id(exercise_name)
        
        sets_payload = []
        for set_idx, set_data in enumerate(sets):
            set_payload = {"type": set_data.get("type", "normal")}
            
            if "rep_range" in set_data:
                rep_range_obj = parse_rep_range(set_data["rep_range"])
                set_payload["rep_range"] = rep_range_obj
            
            if "duration_seconds" in set_data:
                set_payload["duration_seconds"] = set_data["duration_seconds"]
                set_payload["reps"] = None
            
            sets_payload.append(set_payload)
        
        exercise_payload = {
            "exercise_template_id": exercise_template_id,
            "superset_id": None,
            "sets": sets_payload
        }
        exercises_payload.append(exercise_payload)
        logger.debug(f"  Exercise payload for '{exercise_name}': {exercise_payload}")

    payload = {
        "routine": {
            "title": name,
            "folder_id": folder_id,
            "exercises": exercises_payload
        }
    }
    
    logger.debug(f"POST /v1/routines - Payload: {payload}")
    r = requests.post(f"{BASE_URL}/v1/routines", json=payload, headers=headers)
    logger.debug(f"POST /v1/routines - Status: {r.status_code}")
    logger.debug(f"POST /v1/routines - Response: {r.text}")
    r.raise_for_status()
    result = r.json()
    # Response format: {"routine": [{"id": "...", ...}]}
    if "routine" in result and isinstance(result["routine"], list) and len(result["routine"]) > 0:
        routine_id = result["routine"][0]["id"]
    else:
        routine_id = result.get("id", "unknown")
    logger.info(f"Routine created: '{name}' -> ID: {routine_id}")
    return routine_id


# -------------------------------
# Routine definitions
# -------------------------------
# Note: Exercise names should match Hevy's exercise template names
# Common patterns: "Bench Press (Barbell)", "Squat (Barbell)", "Deadlift (Barbell)"

upper_a = [
    ("Bench Press (Barbell)", [
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
    ]),
    ("Incline Press (Dumbbell)", [
        {"type": "normal", "rep_range": "8-10"},
        {"type": "normal", "rep_range": "8-10"},
        {"type": "normal", "rep_range": "8-10"},
    ]),
    ("Lat Pulldown", [
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
    ]),
    ("Seated Cable Row", [
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
    ]),
    ("Lateral Raise (Dumbbell)", [
        {"type": "normal", "rep_range": "12-15"},
        {"type": "normal", "rep_range": "12-15"},
        {"type": "normal", "rep_range": "12-15"},
    ]),
    ("Triceps Pushdown (Cable)", [
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
    ]),
]

lower_a = [
    ("Squat (Barbell)", [
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
    ]),
    ("Leg Press", [
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
    ]),
    ("Leg Extension", [
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
    ]),
    ("Standing Calf Raise", [
        {"type": "normal", "rep_range": "12-15"},
        {"type": "normal", "rep_range": "12-15"},
        {"type": "normal", "rep_range": "12-15"},
        {"type": "normal", "rep_range": "12-15"},
    ]),
    ("Hanging Leg Raise", [
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
    ]),
]

upper_b = [
    ("Pull Up", [
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
        {"type": "normal", "rep_range": "6-8"},
    ]),
    ("Bent Over Row (Barbell)", [
        {"type": "normal", "rep_range": "8"},
        {"type": "normal", "rep_range": "8"},
        {"type": "normal", "rep_range": "8"},
        {"type": "normal", "rep_range": "8"},
    ]),
    ("Incline Press (Dumbbell)", [
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
    ]),
    ("Lateral Raise (Dumbbell)", [
        {"type": "normal", "rep_range": "15"},
        {"type": "normal", "rep_range": "15"},
        {"type": "normal", "rep_range": "15"},
    ]),
    ("Bicep Curl (Barbell)", [
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
        {"type": "normal", "rep_range": "10"},
    ]),
    ("Overhead Triceps Extension", [
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
    ]),
]

lower_b = [
    ("Deadlift (Barbell)", [
        {"type": "normal", "rep_range": "5"},
        {"type": "normal", "rep_range": "5"},
        {"type": "normal", "rep_range": "5"},
    ]),
    ("Romanian Deadlift (Barbell)", [
        {"type": "normal", "rep_range": "8"},
        {"type": "normal", "rep_range": "8"},
        {"type": "normal", "rep_range": "8"},
    ]),
    ("Lying Leg Curl", [
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
        {"type": "normal", "rep_range": "12"},
    ]),
    ("Walking Lunge", [
        {"type": "normal", "rep_range": "20"},
        {"type": "normal", "rep_range": "20"},
    ]),
    ("Seated Calf Raise", [
        {"type": "normal", "rep_range": "15"},
        {"type": "normal", "rep_range": "15"},
        {"type": "normal", "rep_range": "15"},
        {"type": "normal", "rep_range": "15"},
    ]),
]

cardio = [
    ("Treadmill", [
        {"type": "normal", "duration_seconds": 1800}  # 30 min - using normal type with duration
    ])
]

routines = {
    "Upper A – Chest Focus": upper_a,
    "Lower A – Quad Focus": lower_a,
    "Upper B – Back Focus": upper_b,
    "Lower B – Posterior Chain": lower_b,
    "Cardio + Core": cardio
}

# -------------------------------
# Upload
# -------------------------------
# First, test the API connection
logger.info("Testing API connection...")
try:
    test_r = requests.get(f"{BASE_URL}/v1/user/info", headers=headers)
    logger.debug(f"GET /v1/user/info - Status: {test_r.status_code}")
    logger.debug(f"GET /v1/user/info - Response: {test_r.text}")
    test_r.raise_for_status()
    user_info = test_r.json()
    logger.info(f"API connection successful! User: {user_info}")
except Exception as e:
    logger.error(f"API connection failed: {e}")
    print(f"API Error: {e}")
    exit(1)

# Create a folder for the workout routines
FOLDER_NAME = "Upload Script Routines"
logger.info(f"Creating routine folder: '{FOLDER_NAME}'")
try:
    folder_id = create_routine_folder(FOLDER_NAME)
    logger.info(f"Folder created with ID: {folder_id}")
except Exception as e:
    logger.error(f"Failed to create folder: {e}")
    print(f"Folder creation error: {e}")
    folder_id = None  # Continue without folder if creation fails

logger.info(f"Starting upload of {len(routines)} routines to folder '{FOLDER_NAME}'")
for i, (routine_name, exercises) in enumerate(routines.items(), 1):
    logger.info(f"Processing routine {i}/{len(routines)}: '{routine_name}'")
    logger.debug(f"Routine '{routine_name}' contains {len(exercises)} exercises")
    print(f"Creating routine: {routine_name}")
    try:
        routine_id = create_routine(routine_name, exercises, folder_id)
        logger.info(f"Successfully created routine '{routine_name}' with ID: {routine_id}")
    except Exception as e:
        logger.error(f"Failed to create routine '{routine_name}': {e}")
        print(f"  Error: {e}")

logger.info("All routines processed")
print("Done. All routines uploaded.")
