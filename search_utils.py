"""Matnni tozalash, kirill->lotin transliteratsiya va fuzzy qidiruv."""
import re
import unicodedata

from rapidfuzz import fuzz, process

CYR = dict(zip(
    "абвгдеёжзийклмнопрстуфхцчшщъыьэюяўқғҳ",
    ["a","b","v","g","d","e","yo","j","z","i","y","k","l","m","n","o","p","r","s","t",
     "u","f","x","ts","ch","sh","sh","","i","","e","yu","ya","o","q","g","h"],
))
TABLE = str.maketrans(CYR)


def normalize_text(text: str) -> str:
    """'Билли  Джин!' -> 'billi djin'"""
    text = unicodedata.normalize("NFC", text or "").lower().translate(TABLE)
    # é -> e kabi belgilarni soddalashtirish
    text = "".join(c for c in unicodedata.normalize("NFKD", text)
                   if not unicodedata.combining(c))
    text = re.sub(r"['’‘`ʻʼ]", "", text)
    return " ".join(re.sub(r"[^\w]+|_", " ", text).split())


def match_key(text: str) -> str:
    """Talaffuzi yaqin yozuvlarni bir xillashtiradi: 'Billie Jean' ~ 'билли джин'."""
    s = normalize_text(text)
    for old, new in (("dj", "j"), ("ph", "f"), ("kh", "x"), ("ck", "k"),
                     ("ea", "i"), ("ee", "i"), ("ie", "i"), ("oo", "u"), ("w", "v")):
        s = s.replace(old, new)
    return re.sub(r"(.)\1+", r"\1", s)


def fuzzy_search(query: str, library: dict, limit: int = 5, cutoff: int = 70) -> list:
    """library: {video_id: track}. Eng o'xshash treklarni qaytaradi."""
    key = match_key(query)
    if len(key) < 3:
        return []
    choices = {vid: match_key(f"{t['title']} {t['channel']}") for vid, t in library.items()}
    found = process.extract(key, choices, scorer=fuzz.WRatio,
                            limit=limit, score_cutoff=cutoff)
    return [library[vid] for _, _, vid in found]
