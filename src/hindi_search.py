"""Search that matches Hindi and English spellings of the same name ("आज तक" finds "Aaj Tak").

Both sides are reduced to the sound of their consonants, word by word. Pure python, no network."""
import re

WORDS = {"न्यूज़": "news", "न्यूज": "news", "यूट्यूब": "youtube", "म्यूज़िक": "music", "म्यूजिक": "music",
         "सोनी": "sony", "बिज़नेस": "business", "बिजनेस": "business", "इंग्लिश": "english", "किड्स": "kids",
         "टाइम्स": "times", "स्पोर्ट्स": "sports", "नाउ": "now", "नेशन": "nation", "स्टार": "star",
         "इंडिया": "india", "भारतवर्ष": "bharatvarsh", "डिस्कवरी": "discovery", "नेशनल": "national", "नासा": "NASA", "इसरो": "ISRO", "लाइव": "LIVE", "सब": "SAB"}
LETTERS = {"ए": "a", "बी": "b", "सी": "c", "डी": "d", "ई": "e", "एफ": "f", "जी": "g", "एच": "h", "आई": "i",
           "जे": "j", "के": "k", "एल": "l", "एम": "m", "एन": "n", "ओ": "o", "पी": "p", "क्यू": "q", "आर": "r",
           "एस": "s", "टी": "t", "यू": "u", "वी": "v", "डब्ल्यू": "w", "एक्स": "x", "वाई": "y", "जेड": "z"}
SPOKEN = {"LIVE", "KIDS", "NASA", "ISRO", "FIFA", "TED", "UEFA", "WION", "SAB"}  # capitals that are said as a word
VOWELS = "अआइईउऊऋएऐओऔऑ"
DEVA = {"क": "k", "ख": "k", "ग": "g", "घ": "g", "ङ": "n", "च": "c", "छ": "c", "ज": "j", "झ": "j", "ञ": "n",
        "ट": "t", "ठ": "t", "ड": "d", "ढ": "d", "ण": "n", "त": "t", "थ": "t", "द": "d", "ध": "d", "न": "n",
        "प": "p", "फ": "f", "ब": "b", "भ": "b", "म": "m", "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
        "श": "s", "ष": "s", "स": "s", "ह": "h", "ं": "n", "ँ": "n"}
LATIN = [("ksh", "ks"), ("sh", "s"), ("ph", "f"), ("bh", "b"), ("dh", "d"), ("gh", "g"),
         ("kh", "k"), ("th", "t"), ("jh", "j"), ("ck", "k"), ("c", "k"), ("q", "k"), ("w", "v"), ("z", "j"),
         ("x", "ks")]
_DEVA = re.compile("[\u0900-\u097f]")


def has_hindi(s):
    return bool(_DEVA.search(s or ""))


def _spelled(word):
    """"एनडीटीवी" -> "ndtv"; None when the word is not only letter names."""
    out, i = "", 0
    while i < len(word):
        for n in (5, 4, 3, 2, 1):
            if n <= len(word) - i and word[i:i + n] in LETTERS:
                nxt = word[i + n:i + n + 1]
                if nxt and "\u093e" <= nxt <= "\u094d":
                    continue
                out += LETTERS[word[i:i + n]]
                i += n
                break
        else:
            return None
    return out if len(out) > 1 else None


def _finish(first, rest):
    """Double sounds count once, and a last z/j sounds like s (news, series)."""
    out = re.sub(r"(.)\1+", r"\1", first + rest)
    return re.sub("j$", "s", out) if len(out) > 2 else out


def _latin(word):
    if word.isupper() and 2 <= len(word) <= 5 and word not in SPOKEN:
        return "=" + word.lower()  # letters said one by one: NDTV, CID
    w = re.sub("t?chh?", "\1", word.lower())
    for a, b in LATIN:
        w = w.replace(a, b)
    w = w.replace("\1", "c")
    first = "a" if w[:1] in tuple("aeiou") else w[:1]
    return _finish(first, re.sub("[aeiouy]", "", w[1:]))


def key(word):
    word = word.replace("\u200d", "").replace("\u200c", "")
    if word in WORDS:
        return _latin(WORDS[word])
    if not has_hindi(word):
        return _latin(word)
    spelled = _spelled(word)
    if spelled:
        return "=" + spelled
    word = re.sub("ं(?=[पफबभम])", "म", word)
    out = "".join(DEVA.get(ch, ch if ch.isalnum() and ch.isascii() else "") for ch in word)
    if word[:1] in VOWELS:
        return _finish("a", out.replace("y", ""))
    return _finish(out[:1], out[1:].replace("y", ""))


def keys(text):
    words = re.findall("[\\w\u0900-\u097f]+", text or "")
    return [k for k in (key(w) for w in words if w.lower() not in ("and", "एंड", "और")) if k]


def matches(query, text):
    """True when the words of the query sound like the start of consecutive words of the text."""
    q = "".join(keys(query))
    if not q or not (has_hindi(query) or has_hindi(text)):
        return False
    words = keys(text)
    for i in range(len(words)):
        joined = "".join(words[i:])
        if joined.startswith(q):
            if len(q) > 2:
                return True
            ends, total = set(), 0
            for w in words[i:]:
                total += len(w)
                ends.add(total)
            if len(q) in ends:
                return True
    return False
