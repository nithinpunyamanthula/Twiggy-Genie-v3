"""Bounded phrase translations, numeric units and common menu spellings."""

import re

TELUGU = {
    "పల్లీలు వద్దు": "no peanuts",
    "పాలు వద్దు": "no dairy",
    "గుడ్డు వద్దు": "no egg",
    "అవును": "yes",
    "వద్దు": "no",
    "కాదు": "no",
    "రెండు చేయి": "make it two",
    "ఒకటి తీసేయి": "remove one",
    "మొత్తం ఎంత": "what is the total",
    "నా ఆర్డర్ ఎక్కడ": "track my order",
    "కార్ట్ చూపించు": "show cart",
    "శాకాహారం": "veg",
    "వెజ్": "veg",
    "నాన్ వెజ్": "nonveg",
    "శాకాహారి": "veg",
    "కారం తక్కువ": "mild",
    "తక్కువ కారం": "mild",
    "కారంగా": "spicy",
    "కారం": "spicy",
    "పనీర్": "paneer",
    "బిర్యాని": "biryani",
    "బిర్యానీ": "biryani",
    "దోసె": "dosa",
    "దోస": "dosa",
    "మసాలా": "masala",
    "చికెన్": "chicken",
    "ఇడ్లీ": "idli",
    "పల్లీలు": "peanuts",
    "వేరుశెనగ": "peanut",
    "పాలు": "milk",
    "గుడ్డు": "egg",
    "లేకుండా": "free",
    "రూపాయల": "rs",
    "రూపాయలు": "rs",
    "లోపు": "within",
    "నిమిషాల్లో": "minutes",
    "నిమిషాలు": "minutes",
    "ఒక": "one",
    "రెండు": "two",
    "మూడు": "three",
    "కావాలి": "please",
    "నాకు": "get me",
    "ఆర్డర్": "order",
    "చేయి": "please",
    "చూపించు": "show",
}
SPELLINGS = {
    "panner": "paneer",
    "paner": "paneer",
    "paneeer": "paneer",
    "panneer": "paneer",
    "biriyani": "biryani",
    "biriani": "biryani",
    "birayni": "biryani",
    "biryni": "biryani",
    "biriyaniis": "biryani",
    "biriyani's": "biryani",
    "biryanii": "biryani",
    "chiken": "chicken",
    "chikcen": "chicken",
    "dosai": "dosa",
    "dhosas": "dosa",
    "dhosa": "dosa",
    "spicey": "spicy",
    "vegitarian": "vegetarian",
    "peenuts": "peanuts",
    "peants": "peanuts",
    "teekhi": "spicy",
    "mirch": "spicy",
    "pachaas": "50",
    "palleelu": "peanuts",
    "lekunda": "free",
    "kavali": "please",
    "kaaram": "spicy",
    "kaaramga": "spicy",
    "lopu": "ke andar",
    "nimishallo": "minutes",
    "rendu": "two",
    "okati": "one",
}


def translate(t):
    t = re.sub(r"\brs\.(?=\d)", "rs ", t)
    for word in sorted(TELUGU, key=len, reverse=True):
        t = t.replace(word, " " + TELUGU[word] + " ")
    t = re.sub(r"\b[a-z']+\b", lambda m: SPELLINGS.get(m[0], m[0]), t)

    return t


def bounds(t):
    """Read separate money, time, star and heat units before parsing servings."""
    out = {}
    caps, etas = [], []
    strict = r"under|below|less than|cheaper than|fewer than|<"
    inclusive = r"up to|upto|within|at most|no more than|not more than|around|maximum(?: of)?|max|budget(?: of| is| to)?|limit(?: of| is| to)?|<=|≤"
    pattern = (
        rf"(?<!\w)(?:({inclusive}|{strict})\s*)?(₹|rs|inr)?\s*(\d+(?:\.\d+)?)"
        r"(?![\d.])\s*(minutes?|mins?|hours?|hrs?|rupees?|rs|inr|bucks|ke andar|ke neeche|se kam|or less|stars?)?"
    )
    for m in re.finditer(pattern, t):
        op, symbol, num, unit = m.groups()
        if len(num) > 8:
            return {}, "What whole-rupee budget and delivery time should I use?"
        less = int(
            bool((op and re.fullmatch(strict, op)) or unit in ("se kam", "ke neeche"))
        )
        if unit and unit.startswith(("min", "h")):
            etas.append(int(float(num) * (60 if unit.startswith("h") else 1)) - less)
        elif unit and unit.startswith("star"):
            out["min_rating"] = float(num)
        elif symbol or op or unit:
            if "." in num:
                return {}, "What whole-rupee budget should I use?"
            caps.append(int(num) - less)
    if "half an hour" in t or "half hour" in t:
        etas.append(30)
    if caps:
        out["budget"] = min(caps)
    if etas:
        out["max_eta"] = min(etas)
    rating = re.search(
        r"\b(?:rated|rating|stars?) (?:at least |above |of )?(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\+ *(?:rated|rating|stars?)",
        t,
    )
    if rating:
        out["min_rating"] = float(rating[1] or rating[2])
    heat = re.search(
        r"\b(?:spice|heat)(?: level)? (?:of )?(at least |at most |max )?(\d+)", t
    )
    if heat:
        level = int(heat[2])
        if heat[1] != "at least ":
            out["max_spice"] = level
        if heat[1] in (None, "at least "):
            out["min_spice"] = level
    if any(out.get(k, 0) > 5 for k in ("min_rating", "min_spice", "max_spice")):
        return {}, "What rating or spice level between zero and five would you like?"
    if (
        not 1 <= out.get("budget", 1) <= 100000
        or not 1 <= out.get("max_eta", 1) <= 1440
    ):
        return {}, "What positive budget and delivery time should I use?"
    return out, None
