<p align="center">
  <img src="assets/banner.svg" alt="Copilot CLI — Agentic AI Workflow Workshop by Ahmed Dabak" width="100%">
</p>

<p align="center">
  <a href="#"><img src="https://img.shields.io/badge/python-3.8+-3776AB?logo=python&logoColor=white" alt="Python 3.8+"></a>
  <a href="#"><img src="https://img.shields.io/badge/GitHub-Copilot%20CLI-000000?logo=github&logoColor=white" alt="Copilot CLI"></a>
  <a href="#"><img src="https://img.shields.io/badge/format-terminal%20%2B%20pptx-ff8700" alt="Terminal + PPTX"></a>
  <a href="#-license"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
</p>

<h1 align="center">Agentic AI Workflow Workshop</h1>

<p align="center">
  A hands-on walkthrough of the <strong>GitHub Copilot CLI</strong> — delivered as a
  self-contained terminal slideshow, exportable to PowerPoint.
</p>

---

## ✨ Overview

This repository is the material for an **agentic AI workflow** workshop centered on the
GitHub Copilot CLI. Instead of static slides, the deck is a **live terminal presentation**
rendered in a GitHub-dark palette with box-drawing UI and ASCII art — the same environment
your audience actually works in.

Every slide can also be exported **pixel-faithfully to a `.pptx`**, so you can present from
a terminal or from PowerPoint without maintaining two sources of truth.

## 🚀 Quick Start

```bash
# Clone
git clone git@github.com:ahmeddabak/agentic-ai-workflow.git
cd agentic-ai-workflow

# Run the terminal slideshow
python3 copilot-presentation.py
```

**Navigation** — `→` / `Space` next · `←` previous · `q` quit.

## 📽️ Export to PowerPoint

Each terminal slide is captured through a tiny ANSI terminal emulator, painted with a real
monospace font, and embedded full-bleed on a 16:9 slide.

```bash
pip install python-pptx pillow
python3 export-pptx.py
# → copilot-presentation.pptx  (32 slides)
```

## 🧭 What the Workshop Covers

The deck walks through the Copilot CLI command surface and the workflow around it:

| Area | Commands |
|------|----------|
| **Getting started** | `/login`, `/init`, `/model`, `theme` |
| **Working with context** | `/instructions`, `/skills`, `/compact`, `/clear` |
| **Thinking & asking** | `/ask`, `/rubber-duck`, `/research`, `/plan`, `/autopilot` |
| **Scaling the work** | `/agents`, `/fleet`, `/tasks`, `/add-dir`, `/keep-alive` |
| **Reviewing & shipping** | `/review`, `/diff`, `/mcp`, `/chronicle` |

It closes with live demos and a candid look at recognizing — and avoiding — **AI slop**.

## 📂 Project Structure

```
.
├── copilot-presentation.py    # The terminal slideshow (slides + renderer)
├── export-pptx.py             # Renders each slide to a PNG and builds the .pptx
├── copilot-presentation.pptx  # Generated PowerPoint deck (32 slides)
└── assets/
    └── banner.svg             # Repository banner
```

## 🛠️ Requirements

- Python **3.8+**
- A terminal with 256-color and Unicode box-drawing support (any modern terminal)
- For export only: `python-pptx`, `pillow`, and a DejaVu Sans Mono font

## 📄 License

Released under the [MIT License](LICENSE).

---

<p align="center">
  Made by <strong>Ahmed Dabak</strong>
</p>
