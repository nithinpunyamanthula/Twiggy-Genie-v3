"""Hugging Face entry point. Keep the public ordering contract at the root."""

import os
import sys
import tempfile
from time import monotonic
from pathlib import Path
from zipfile import ZipFile

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

import spaces
import gradio as gr
import torch  # noqa: F401 - load the Spaces torch hooks before the GPU worker forks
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
from genie.cpu_search import CPUWorker
from genie.discovery import Ranker, describe, embed
from genie.main import app
from genie.models import CITIES, TAGS
from genie.protocol import endpoint


@spaces.GPU(duration=40)
def rank_gpu(query, labels, deadline):
    # The scheduler may deliver a worker after the caller has switched to CPU.
    if monotonic() >= deadline:
        return []  # The expired request no longer needs inference.
    return embed(query, labels, "cuda")


ranker = Ranker(gpu=rank_gpu, cpu=CPUWorker())


def run_search(query, city, diet, tags, budget, *, cpu_only=False):
    try:
        return describe(query, city, diet, tags, budget, ranker, cpu_only=cpu_only)
    except ValueError as exc:
        raise gr.Error(str(exc)) from None


def discover(query, city, diet, tags, budget):
    """Rank eligible menu items. Fall back to CPU if ZeroGPU is busy."""
    return run_search(query, city, diet, tags, budget)


def discover_cpu(query, city, diet, tags, budget):
    """Use the same semantic model and menu filters without a GPU request."""
    return run_search(query, city, diet, tags, budget, cpu_only=True)


with gr.Blocks(title="Twiggy Genie | Find a dish") as demo:
    gr.Markdown(
        "# Find a dish by description\n"
        "Search by name or description. MiniLM switches to CPU if the GPU is busy. "
        "Each result shows one offer per dish. Use the filters for all restrictions. "
        "These settings are separate from your account. Ingredient tags cannot "
        "rule out cross-contact. [Open Twiggy Genie](/) to review and order."
    )
    query = gr.Textbox(label="What sounds good?", value="a warm rice dish", max_lines=2)
    with gr.Row():
        city = gr.Dropdown(CITIES, value="Hyderabad", label="City")
        diet = gr.Dropdown(cat.DIETS, value="veg", label="Diet")
        budget = gr.Slider(50, 2000, value=500, step=10, label="Max rupees per dish")
    tags = gr.CheckboxGroup(TAGS, label="Exclude listed allergens")
    with gr.Row():
        button = gr.Button("Find matching dishes", variant="primary")
        cpu_button = gr.Button("Search on CPU")
    results = gr.Textbox(label="Closest matches", lines=12, interactive=False)
    fields = [query, city, diet, tags, budget]
    button.click(discover, fields, results, api_name="discover")
    cpu_button.click(discover_cpu, fields, results, api_name="discover_cpu")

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
