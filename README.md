# Agency Lead Generation — Orchestrator-Worker Pattern

A demo multi-agent pipeline for B2B lead generation. An **orchestrator** coordinates five specialist **workers** that find prospects, enrich records, qualify leads, research pain points, and draft personalized outreach emails.

Built with the [Anthropic Python SDK](https://github.com/anthropics/anthropic-sdk-python) and Claude (`claude-sonnet-4-5`). Workers use LLM calls to simulate data that production systems would fetch from APIs (LinkedIn, Clearbit, Apollo, etc.).

## Pipeline

```
ICP (Ideal Customer Profile)
    ↓
[Worker 1] Prospect Finder    → raw company list
    ↓
[Worker 2] Enricher           → website, contact, tech stack, signals
    ↓
[Worker 3] Qualifier          → scores each lead 1–10, filters
    ↓
[Worker 4] Pain Researcher    → deep dive on qualified leads only
    ↓
[Worker 5] Outreach Writer    → personalized email per top lead
    ↓
Final output: qualified leads + email drafts (printed to console)
```

| Worker | Role |
|--------|------|
| `ProspectFinder` | Finds companies matching the ICP |
| `Enricher` | Adds decision-maker, tech stack, recent signals |
| `Qualifier` | Scores leads; only 7+ (configurable) proceed |
| `PainResearcher` | Builds a 3-bullet pain brief + hook |
| `OutreachWriter` | Drafts subject + body under 120 words |

All workers share the same contract: `run(task, context) -> dict` with `status`, `worker`, and `data` or `error`.

## Prerequisites

- **Python 3.10+** (3.11+ recommended)
- An [Anthropic API key](https://console.anthropic.com/)

## Quick start

### 1. Clone the repository

```bash
git clone <your-repo-url> multiagent-pattern-1
cd multiagent-pattern-1
```

Replace `<your-repo-url>` with your Git remote (for example `https://github.com/you/multiagent-pattern-1.git`).

### 2. Create a virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate   # macOS / Linux
# .venv\Scripts\activate    # Windows
```

### 3. Install dependencies

```bash
pip install anthropic python-dotenv
```

### 4. Configure environment variables

Create a `.env` file in the project root (it is listed in `.gitignore` and will not be committed):

```bash
touch .env
```

Add your API key:

```env
ANTHROPIC_API_KEY=sk-ant-api03-...
```

Get a key from the [Anthropic Console](https://console.anthropic.com/). Do not commit `.env` or share your key.

**Alternative:** export the variable in your shell instead of using `.env`:

```bash
export ANTHROPIC_API_KEY=sk-ant-api03-...
```

The script calls `load_dotenv()` on startup, so either approach works.

### 5. Run the pipeline

```bash
python orchestrator_agent.py
```

If `ANTHROPIC_API_KEY` is missing, the script prints a pipeline preview and exits without calling the API.

When the key is set, you will see stage-by-stage progress in the terminal and a **sample finished draft** (subject + body) for the first qualified lead.

## Example output

The demo uses a built-in ICP (SaaS, DTC e-commerce, B2B fintech; 20–200 headcount; US/Canada/UK) and agency pitch. Typical console output:

```
======================================================================
AGENCY LEAD GEN PIPELINE
======================================================================

[Stage 1] Prospect Finder — searching for companies matching ICP...
          Found 10 companies

[Stage 2] Enricher — enriching 10 records...
...

[Done] N ready-to-send drafts produced.
```

## Customization

Edit the `if __name__ == "__main__":` block at the bottom of `orchestrator_agent.py`:

- **`ICP`** — industries, headcount, geography, buying signals
- **`AGENCY_SERVICES`** — what you sell (used by the Qualifier)
- **`AGENCY_PITCH`** — positioning (used by the Outreach Writer)
- **`AgencyLeadGenSystem(score_threshold=7)`** — minimum score to pass the Qualifier gate

To use the orchestrator from your own code:

```python
from orchestrator_agent import AgencyLeadGenSystem

system = AgencyLeadGenSystem(score_threshold=7)
output = system.run(icp, agency_services, agency_pitch)

for lead in output["qualified_leads"]:
    print(lead.get("_draft"))
```

## Project layout

```
multiagent-pattern-1/
├── orchestrator_agent.py   # Workers + orchestrator + demo entrypoint
├── .env                    # Your API key (create locally, not in git)
├── .gitignore
└── README.md
```

## Production notes

This repo is a **pattern demo**, not production lead-gen software:

- **Prospect Finder** — replace LLM-generated companies with real APIs (LinkedIn Sales Navigator, Crunchbase, Apollo, Google Places, etc.).
- **Enricher** — swap for Clearbit, Hunter.io, BuiltWith, or similar.
- **Pain Researcher** — feed real website copy, LinkedIn posts, and job listings.
- **Cost** — each company triggers multiple Claude calls; the Qualifier gate limits expensive stages to high-scoring leads only.

## License

Use and adapt as needed for learning and experimentation.
