VOWELS = "aeəıioöuü"

def split_syllables(word: str):
    """
    Splits Azerbaijani word into syllables.
    Rule: A syllable always has one vowel.
    Consonants are attached to the following vowel if possible (CV),
    otherwise to the preceding vowel (CVC).
    """
    syllables = []
    word = word.lower()
    
    # Simple heuristic approach:
    # 1. Identify vowels.
    # 2. Assign consonants between vowels.
    #    - V-CV -> V-CV (a-na)
    #    - V-CCV -> VC-CV (gəl-di)
    #    - V-CCCV -> VCC-CV (sərt-lik -> sər-tlik? No, az: sərt-lik VC-CCV? Usually VC-CV. kə-ndli -> kənd-li)
    
    # Let's use a regex-based or state-based approach for robustness.
    # Or iterate and build.
    
    # New Implementation:
    # Find all vowel indices
    vowel_indices = [i for i, char in enumerate(word) if char in VOWELS]
    
    if not vowel_indices:
        return [word] # No vowels, return as is (e.g. abbreviations)

    start = 0
    result = []
    
    for k in range(len(vowel_indices)):
        v_idx = vowel_indices[k]
        
        # Determine the end of this syllable
        # If this is the last vowel, the syllable goes to the end of the word
        if k == len(vowel_indices) - 1:
            end = len(word)
        else:
            # Look ahead to the next vowel
            next_v_idx = vowel_indices[k+1]
            consonants_between = next_v_idx - v_idx - 1
            
            if consonants_between == 0:
                # V-V -> V-V (a-i-lə)
                end = v_idx + 1
            elif consonants_between == 1:
                # V-C-V -> V-CV (a-na)
                # The single consonant belongs to the NEXT syllable
                end = v_idx + 1
            elif consonants_between == 2:
                # V-CC-V -> VC-CV (gəl-di)
                # Split in the middle
                end = v_idx + 2
            elif consonants_between == 3:
                # V-CCC-V -> VCC-CV (sərt-lik -> sər-tlik? No. Kənd-li -> VCC-CV)
                # Usually split after 2nd consonant?
                # kənd-li (nd-l), qorx-maq (rx-m)
                # dinc-lik (nc-l)
                # So usually first 2 go to prev, last 1 goes to next.
                end = v_idx + 3
            else:
                # Fallback: Split in middle
                end = v_idx + 1 + (consonants_between // 2)
        
        result.append(word[start:end])
        start = end
        
    return result

def find_stress(word: str) -> int:
    """
    Returns the index of the syllable that carries the stress.
    Default rule: Stress is on the last syllable.
    Exceptions:
    - Adverbs (bayağı, dünən, bildir)
    - Some suffixes (-ma/-mə negation, -ca/-cə) shift stress.
    - Foreign words.
    
    Returns: 1-based index of the syllable.
    """
    sylls = split_syllables(word)
    if not sylls:
        return 0
        
    # Default: Last syllable
    stress_idx = len(sylls)
    
    # Exception Check 1: Negation suffix -ma/-mə (shifts stress to preceding syllable)
    # Simple check: if word ends with ma/mə and is a verb (hard to know without POS tagger).
    # But let's check common endings.
    
    # Exception Check 2: Specific words (dictionary based)
    exceptions = {
        "bayaq": 1,
        "dünən": 1,
        "bildir": 1,
        "necə": 1,
        "niyə": 1,
        "ancaq": 1,
        "sanki": 1,
        "bəlkə": 1
    }
    
    if word in exceptions:
        return exceptions[word]
    
    # Check for suffixes that reject stress (clitics)
    # -dır, -dir, -dur, -dür (predicative)
    # -lar, -lər (plural) - actually accepts stress usually (kitablar - stress on lar), 
    # but in predicative context 'müəllimdirlər' -> stress on 'lim'.
    
    # Simplified Logic:
    # If ends with predicative suffixes, shift stress back.
    unstressed_suffixes = ["dır", "dir", "dur", "dür", "tir", "tır", "tur", "tür", "casına", "cəsinə"]
    
    for sfx in unstressed_suffixes:
        if word.endswith(sfx):
            # Shift stress back by the syllable count of the suffix
            # 'dir' is 1 syllable.
            # But we need to know if it's actually that suffix.
            # Heuristic:
            stress_idx -= 1
            break
            
    return max(1, stress_idx)
