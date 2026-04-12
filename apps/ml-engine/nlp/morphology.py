import json
import os

data_path = os.path.join(os.path.dirname(__file__), "..", "data", "suffixes.json")
try:
    with open(data_path, encoding="utf-8") as f:
        SUFFIXES = json.load(f)
        # Sort suffixes by length descending to match longest possible suffix first
        SUFFIXES.sort(key=len, reverse=True)
except FileNotFoundError:
    SUFFIXES = []

def analyze_word(word: str):
    """
    Iteratively removes suffixes from the end of the word until no known suffix matches
    or the remaining stem is too short.
    Returns: (root, [list_of_suffixes_found])
    """
    detected_suffixes = []
    current_stem = word
    
    while True:
        found = False
        # Stop if stem is too short (e.g. 2 chars or less) - heuristic
        if len(current_stem) <= 2:
            break

        for suffix in SUFFIXES:
            if current_stem.endswith(suffix):
                # Basic check: don't strip if remaining part becomes empty
                if len(current_stem) - len(suffix) > 0:
                    detected_suffixes.insert(0, suffix)
                    current_stem = current_stem[:-len(suffix)]
                    found = True
                    break # Restart loop with new stem
        
        if not found:
            break
            
    return current_stem, detected_suffixes
