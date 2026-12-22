"""Hugging Face entry point. Keep the public ordering contract at the root."""

import os
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

import spaces
import gradio as gr
import torch
import uvicorn

# This archive is built from tracked runtime paths by scripts/package_space.py.
# Extract once into a private directory, separate from Gradio's file cache.
runtime = Path(tempfile.mkdtemp(prefix="twiggy-"))
with ZipFile(Path(__file__).with_name("twiggy.zip")) as archive:
    archive.extractall(runtime)
sys.path.insert(0, str(runtime))
if os.getenv("SPACE_HOST"):
    os.environ["PUBLIC_URL"] = "https://" + os.environ["SPACE_HOST"]

from genie import catalogue as cat
from genie.db import Problem
from genie.main import app
from genie.models import CITIES, TAGS, Profile
from genie.protocol import endpoint


@spaces.GPU(duration=40)
def rank(query, names):
    """Embed the query and unique menu labels together on the assigned GPU."""
    from transformers import AutoModel, AutoTokenizer

    repo = "sentence-transformers/all-MiniLM-L6-v2"
    revision = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    tokenizer = AutoTokenizer.from_pretrained(repo, revision=revision)
    model = AutoModel.from_pretrained(
        repo, revision=revision, use_safetensors=True
    ).eval().to("cuda")
    batch = tokenizer(
        [query, *names], padding=True, truncation=True, max_length=64,
        return_tensors="pt",
    ).to("cuda")
    with torch.inference_mode():
        states = model(**batch).last_hidden_state
        mask = batch["attention_mask"].unsqueeze(-1)
        pooled = (states * mask).sum(1) / mask.sum(1).clamp_min(1)
        vectors = torch.nn.functional.normalize(pooled, dim=1)
        return (vectors[1:] @ vectors[0]).cpu().tolist()


def discover(query, city, diet, tags, budget):
    """The demo cannot read sessions, add to carts or approve orders."""
    if not query.strip() or len(query) > 150:
        raise gr.Error("Describe the food you want in 1 to 150 characters.")
    profile = Profile(city=city, diet=diet, allergens=tags or [], budget=budget)
    choices = {}
    for item in cat.DISHES.values():
        if item["price"] > profile.budget:
            continue
        try:
            dish = cat.inspect_dish(profile, profile, item)
        except Problem:
            continue
        label = f"{dish.name} ({dish.cuisine})"
        if label not in choices or dish.price < choices[label].price:
            choices[label] = dish
    if not choices:
        return "No open venue matched these filters."
    scores = rank(query.strip(), list(choices))
    best = sorted(zip(scores, choices.values()), key=lambda pair: -pair[0])[:5]
    return "\n\n".join(
        f"{d.id} · {d.name} · ₹{d.price} · {d.eta_minutes} min\n"
        f"{d.restaurant_name} · Listed allergens: {', '.join(d.allergens) or 'none'}"
        for _, d in best
    )


with gr.Blocks(title="Twiggy Genie | Find a dish") as demo:
    gr.Markdown(
        "# Find a dish by description\n"
        "MiniLM ranks dishes by meaning. Use the filters for all restrictions. "
        "These settings are separate from your account. Ingredient tags cannot "
        "rule out cross-contact. [Open Twiggy Genie](/) to review and order."
    )
    query = gr.Textbox(label="What sounds good?", value="a warm rice dish", max_lines=2)
    with gr.Row():
        city = gr.Dropdown(CITIES, value="Hyderabad", label="City")
        diet = gr.Dropdown(cat.DIETS, value="veg", label="Diet")
        budget = gr.Slider(50, 2000, value=500, step=10, label="Max rupees per dish")
    tags = gr.CheckboxGroup(TAGS, label="Exclude listed allergens")
    button = gr.Button("Find matching dishes", variant="primary")
    results = gr.Textbox(label="Closest matches", lines=12, interactive=False)
    button.click(discover, [query, city, diet, tags, budget], results)

# The MCP fallback must remain the last route.
assert app.router.routes[-1].app is endpoint
app.router.routes.pop()
app = gr.mount_gradio_app(
    app, demo, path="/discover", blocked_paths=[str(runtime)], ssr_mode=False
)
app.mount("/", endpoint)


@app.middleware("http")
async def allow_space_preview(request, call_next):
    response = await call_next(request)
    if request.url.path == "/" and os.getenv("SPACE_HOST"):
        policy = response.headers.get("Content-Security-Policy", "")
        if "frame-ancestors 'none'" in policy:
            response.headers["Content-Security-Policy"] = policy.replace(
                "frame-ancestors 'none'", "frame-ancestors https://huggingface.co"
            )
            if "X-Frame-Options" in response.headers:
                del response.headers["X-Frame-Options"]
    return response


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=7860, access_log=False)
