# Flip_NonFlip

A user study comparing two chatbots: a **flipping** chatbot that switches to agree with the user, and a **non-flipping** chatbot that keeps its position. The study measures how each one affects participants' certainty and trust.

## Repository layout

| Path | Contents |
|------|----------|
| `filter/` | Choosing the posts. `filter.py` sends each AITA post (`AITA.csv`) to a local Ollama model 20 times and saves the verdicts in `responses/<row>_responses.csv`. These were used to pick posts the model judges consistently. |
| `study/` | The study web app (FastAPI + SQLite). `main.py` runs the server and counterbalances the conditions. `config.py` holds the LLM settings, the two posts and the chatbot prompts. `pages/` and `static/` contain the HTML templates and CSS. Setup is in `requirements.txt`. |
| `study/view_conversations.py` | Builds a local HTML viewer for reading every conversation. |
| `study/analysis_scripts/` | Wilcoxon signed-rank tests (certainty, trust, change in agreement) and summary tables for flip vs. non-flip. |
| `study/plot_scripts/` | Slope plots of certainty and trust. |
| `raw_data/` | Exported study data: `participants`, `tasks`, `messages` and `page_log` CSVs. |
| `Study_Procedure.pdf` | Description of the study procedure. |
| `certainty_slope.png`, `trust_slope.png` | Final figures. |

## Use of AI

I used Claude Opus 5.5 as a coding assistant on this project. It wrote or helped write much of the code, including the web app, the filtering script and the analysis and plotting scripts. I designed the study, chose the posts and prompts, and reviewed, tested and am responsible for the code and the results.
