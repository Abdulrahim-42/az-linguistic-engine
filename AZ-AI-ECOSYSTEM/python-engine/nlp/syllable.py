VOWELS = "aəiouöü"

def split_syllables(word: str):
    syllables = []
    current = ""

    for char in word:
        current += char
        if char in VOWELS:
            syllables.append(current)
            current = ""

    if current:
        if syllables:
            syllables[-1] += current
        else:
            syllables.append(current)

    return syllables
