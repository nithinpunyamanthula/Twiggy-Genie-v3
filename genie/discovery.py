"""Read-only menu retrieval. No account state or model dependency at import time."""

from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass
from functools import lru_cache
import logging
import math
import re
from threading import Lock
from time import monotonic

from . import catalogue as cat
from .db import Problem
from .language import normalize, parse
from .models import Dish, Profile, Restrictions

LOG = logging.getLogger(__name__)
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"

# Culinary search terms only. These never establish ingredients or eligibility.
RELATED = {
    "biryani": "rice fragrant layered pulao",
    "khichdi": "porridge comfort",
    "paneer": "cottage cheese",
    "dal": "lentil curry comfort",
    "chole": "chickpea curry",
    "aloo": "potato",
    "paratha": "flatbread stuffed breakfast",
    "dosa": "crepe pancake crispy breakfast",
    "idli": "steamed cake breakfast",
    "vada": "fritter crisp snack",
    "upma": "porridge breakfast",
    "chaat": "street snack tangy",
    "puri": "street snack crunchy",
    "salad": "fresh light greens",
    "noodle": "noodles stir fry",
    "prawn": "shrimp seafood",
    "fish": "seafood",
    "crab": "seafood",
    "dessert": "sweet treat mithai",
    "roll": "wrap handheld",
    "thali": "platter meal",
}
PORTION = re.compile(r"\s+\((regular|large|combo|special)\)$", re.I)


def tokens(text):
    return {w.removesuffix("s") for w in re.findall(r"[a-z]+", text.casefold())}


@dataclass(frozen=True)
class Match:
    dish: Dish
    label: str
    direct: frozenset
    related: frozenset


def candidates(query, profile):
    """Keep one eligible offer per base dish, preserving an explicit portion choice."""
    parsed, error = parse(query)
    if error:
        raise ValueError(error)
    rules = cat.combine(
        profile,
        Restrictions(
            **{k: v for k, v in parsed.items() if k in Restrictions.model_fields}
        ),
    )
    requested = tokens(query)
    families = {}
    for rid, venue in cat.RESTAURANTS.items():
        if venue["city"] != profile.city or not venue["is_open"]:
            continue
        km = cat.distance(profile, venue)
        for raw in cat.MENU[rid]:
            if raw["price"] > rules.budget:
                continue
            if parsed.get("nonveg_only") and raw["veg_type"] != "nonveg":
                continue
            if (
                not parsed.get("min_spice", 0)
                <= raw["spice_level"]
                <= parsed.get("max_spice", 5)
            ):
                continue
            try:
                dish = cat.inspect_dish(profile, rules, raw, km)
            except Problem:
                continue
            base = PORTION.sub("", dish.name)
            portion = tokens(dish.name) - tokens(base)
            key = (
                -len(portion & requested),
                dish.price,
                -dish.rating,
                dish.eta_minutes,
                dish.id,
            )
            if base not in families or key < families[base][0]:
                families[base] = key, dish

    result = []
    for base, (_, dish) in sorted(families.items()):
        direct = tokens(base)
        cuisine = tokens(dish.cuisine)
        related = set(cuisine)
        for word in direct | cuisine:
            related.update(tokens(RELATED.get(word, "")))
        context = " ".join(sorted(related - direct - cuisine))
        label = f"{base}, {dish.cuisine}. {context}".strip()
        result.append(Match(dish, label, frozenset(direct), frozenset(related)))
    # The parser consumes negative ingredient expressions before returning a dish query.
    terms = tokens(parsed.get("query", ""))
    vocabulary = {w for match in result for w in match.direct | match.related}
    if not terms:
        terms = (
            (requested & vocabulary) - set(rules.allergens) - {"veg", "nonveg", "jain"}
        )
        if not terms and parsed.get("cuisine"):
            terms = tokens(parsed["cuisine"])
    terms -= {"large", "regular", "combo", "special", "veg", "nonveg"}
    # An absent requested food cannot be silently replaced by a partial match.
    if terms:
        result = [m for m in result if terms <= (m.direct | m.related)]
    return result, terms


@lru_cache(maxsize=2)
def _model(device):
    from transformers import AutoModel, AutoTokenizer

    # Prefer the pinned local snapshot to avoid network calls on warm workers.
    for offline in (True, False):
        try:
            tokenizer = AutoTokenizer.from_pretrained(
                MODEL, revision=REVISION, local_files_only=offline
            )
            model = AutoModel.from_pretrained(
                MODEL, revision=REVISION, local_files_only=offline, use_safetensors=True
            )
            break
        except OSError:
            if not offline:
                raise
    return tokenizer, model.eval().to(device)


def embed(query, labels, device):
    """Identical masked mean pooling and cosine similarity on CPU and GPU."""
    import torch

    tokenizer, model = _model(device)
    batch = tokenizer(
        [query, *labels],
        padding=True,
        truncation=True,
        max_length=64,
        return_tensors="pt",
    ).to(device)
    with torch.inference_mode():
        states = model(**batch).last_hidden_state
        mask = batch["attention_mask"].unsqueeze(-1)
        pooled = (states * mask).sum(1) / mask.sum(1).clamp_min(1)
        vectors = torch.nn.functional.normalize(pooled, dim=1)
        return (vectors[1:] @ vectors[0]).cpu().tolist()


def checked(values, count):
    if len(values) != count or not all(
        math.isfinite(x) and abs(x) <= 1.001 for x in values
    ):
        raise ValueError("Invalid embedding scores")
    return values


class Ranker:
    """Bound accelerator waits and keep a single in-flight GPU request per process."""

    def __init__(self, gpu=None, cpu=embed, wait=8, cooldown=90):
        self.gpu, self.cpu = gpu, cpu
        self.wait, self.cooldown = wait, cooldown
        self.pool = ThreadPoolExecutor(max_workers=1) if gpu else None
        self.lock, self.cpu_lock = Lock(), Lock()
        self.pending = None
        self.retry_after = 0

    def scores(self, query, labels, cpu_only=False):
        job = None
        if self.gpu and not cpu_only:
            with self.lock:
                if self.pending is not None and self.pending.done():
                    self.pending = None
                if self.pending is None and monotonic() >= self.retry_after:
                    # Preserve the caller's Gradio context for the Spaces scheduler.
                    job = self.pool.submit(
                        copy_context().run,
                        self.gpu,
                        query,
                        labels,
                        monotonic() + self.wait,
                    )
                    self.pending = job
        if job is not None:
            try:
                scores = checked(job.result(timeout=self.wait), len(labels))
                return scores, "MiniLM · GPU"
            except Exception as exc:
                job.cancel()
                with self.lock:
                    self.retry_after = monotonic() + self.cooldown
                LOG.warning(
                    "GPU search unavailable (%s), using CPU", type(exc).__name__
                )
        try:
            with self.cpu_lock:
                scores = checked(self.cpu(query, labels, "cpu"), len(labels))
            mode = "MiniLM · CPU"
            if self.gpu and not cpu_only:
                mode += " (GPU fallback)"
            return scores, mode
        except Exception as exc:
            LOG.warning(
                "CPU model unavailable (%s), using keywords", type(exc).__name__
            )
            return [0.0] * len(labels), "Keyword search · model unavailable"


def search(query, profile, ranker, cpu_only=False):
    if not isinstance(query, str) or not query.strip() or len(query) > 150:
        raise ValueError("Describe the food you want in 1 to 150 characters.")
    query = normalize(query)
    if not tokens(query):
        raise ValueError("Enter a food name or description.")
    matches, terms = candidates(query, profile)
    if not matches:
        return [], "No eligible match for this description and these filters."
    values, mode = ranker.scores(query, [m.label for m in matches], cpu_only)
    if mode.startswith("Keyword") and not terms:
        return [], mode + ". Try a specific food name."

    def key(pair):
        match, cosine = pair
        direct = len(terms & match.direct)
        # Within equally relevant families, prefer literal names and requested dishes.
        lexical = direct / max(1, len(terms))
        score = 0.75 * cosine + 0.25 * lexical
        d = match.dish
        exact = bool(terms) and terms == match.direct
        return (not exact, -score, -d.rating, d.price, d.eta_minutes, d.id)

    ranked = sorted(zip(matches, values, strict=True), key=key)
    return [m.dish for m, _ in ranked[:5]], mode


def describe(query, city, diet, tags, budget, ranker, *, cpu_only=False):
    profile = Profile(city=city, diet=diet, allergens=tags or [], budget=budget)
    dishes, mode = search(query, profile, ranker, cpu_only)
    return "\n\n".join(
        [mode]
        + [
            f"{d.id} · {d.name} · ₹{d.price} · {d.eta_minutes} min\n"
            f"{d.restaurant_name} · Listed allergens: {', '.join(d.allergens) or 'none'}"
            for d in dishes
        ]
    )
