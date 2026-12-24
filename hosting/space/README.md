---
title: Twiggy Genie v3
emoji: 🥘
colorFrom: yellow
colorTo: red
sdk: gradio
sdk_version: 6.34.0
python_version: "3.12"
app_file: app.py
pinned: false
short_description: Food ordering simulator with chat and eight MCP tools
models:
  - sentence-transformers/all-MiniLM-L6-v2
---

# Twiggy Genie v3

[Order in chat](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/) · [Search the menu with MiniLM](https://nithinpunyamanthula-twiggy-genie-v3.hf.space/discover/) · [Source and evaluation](https://github.com/nithinpunyamanthula/Twiggy-Genie-v3)

Use fictional details only. The simulator makes no payments. The free Space can sleep and lose local data. Each private session starts with a fresh guest. The optional Gradio search uses its own filters, groups portion variants and ranks eligible dishes with MiniLM. If a GPU is busy, search continues on CPU. Choose **Search on CPU** to skip the queue. Checkout stays inside Twiggy Genie.

The deployment archive contains the backend, compiled UI and the two serving catalogues. Generate it from the public source with `python scripts/package_space.py`.
