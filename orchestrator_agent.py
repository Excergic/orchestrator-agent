"""
Agency Lead Generation — Orchestrator-Worker Pattern
=====================================================

Real-world use case: A marketing agency wants to find B2B prospects
(businesses that need marketing services) and produce personalized
outreach drafts for the best ones.

PIPELINE:
    ICP (Ideal Customer Profile)
        ↓
    [Worker 1] Prospect Finder    → raw company list
        ↓
    [Worker 2] Enricher           → adds website, contact, tech stack
        ↓
    [Worker 3] Qualifier          → scores each lead 1–10, filters
        ↓
    [Worker 4] Pain Researcher    → digs into top leads only
        ↓
    [Worker 5] Outreach Writer    → personalized email per top lead
        ↓
    Final output: CSV + email drafts

USAGE:
    pip install anthropic
    export ANTHROPIC_API_KEY=sk-ant-...
    python agency_leadgen.py
"""

import json
import os
from anthropic import Anthropic
from dotenv import load_dotenv

load_dotenv()

# Single shared client. In production you'd pass this in.
client = Anthropic()
MODEL = "claude-sonnet-4-5"


# ---------------------------------------------------------------------------
# Helper: a thin wrapper so workers don't repeat boilerplate
# ---------------------------------------------------------------------------
def llm(system, user, max_tokens=1024):
    """Call Claude with a system + user prompt, return plain text."""
    resp = client.messages.create(
        model=MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    return resp.content[0].text


def llm_json(system, user, max_tokens=2048):
    """Call Claude and parse a JSON response. Strips ```json fences if present."""
    raw = llm(system, user, max_tokens)
    cleaned = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    return json.loads(cleaned)


# ===========================================================================
# WORKERS — each one is a specialist. Same contract: run(task, context) -> dict
# ===========================================================================

class BaseWorker:
    """Standard worker contract — every worker returns the same shape."""
    name = "base"

    def run(self, task, context=None):
        try:
            data = self.execute(task, context or {})
            return {"status": "success", "worker": self.name, "data": data}
        except Exception as e:
            return {"status": "failed", "worker": self.name, "error": str(e)}

    def execute(self, task, context):
        raise NotImplementedError


# --- Worker 1: Prospect Finder -------------------------------------------
class ProspectFinder(BaseWorker):
    """
    In production: hits LinkedIn Sales Navigator API, Crunchbase, Google Maps
    Places API, Apollo.io, etc. Here we simulate the output an LLM would
    receive after a real scrape.

    NOTE: For the demo, we ask Claude to generate plausible-looking companies
    matching the ICP. Replace `execute()` with real API calls in production.
    """
    name = "prospect_finder"

    def execute(self, task, context):
        icp = context["icp"]
        prompt = f"""Find 10 realistic-sounding B2B companies that match this Ideal Customer Profile:

{json.dumps(icp, indent=2)}

Return JSON array. Each company has: name, industry, hq_city, est_headcount, website_guess.
Make them feel real — varied names, realistic mid-market sizes. Return ONLY the JSON array."""

        companies = llm_json(
            system="You are a B2B prospect researcher. You return only valid JSON arrays.",
            user=prompt,
            max_tokens=1500,
        )
        return {"companies": companies, "count": len(companies)}


# --- Worker 2: Enricher --------------------------------------------------
class Enricher(BaseWorker):
    """
    In production: Clearbit, Apollo, Hunter.io, BuiltWith, LinkedIn API.
    Here: ask the LLM to plausibly fill in the fields a real enrichment
    API would return.
    """
    name = "enricher"

    def execute(self, task, context):
        company = context["company"]
        prompt = f"""Enrich this B2B company record with plausible details an enrichment API would return:

{json.dumps(company)}

Add: decision_maker_name, decision_maker_title, tech_stack (3-4 items),
recent_signal (one piece of recent news/activity, e.g. "raised Series A",
"hiring growth roles", "launched new product line"), marketing_maturity
(one of: "none", "basic", "intermediate", "advanced").

Return ONLY the enriched JSON object (include all original fields)."""

        enriched = llm_json(
            system="You enrich B2B records with realistic plausible data.",
            user=prompt,
            max_tokens=600,
        )
        return enriched


# --- Worker 3: Qualifier -------------------------------------------------
class Qualifier(BaseWorker):
    """The gatekeeper. Decides which leads are worth deeper investment."""
    name = "qualifier"

    def execute(self, task, context):
        lead = context["lead"]
        agency_services = context["agency_services"]

        prompt = f"""You are a senior biz dev rep at a marketing agency offering: {agency_services}

Score this lead from 1-10 on how likely they NEED our services right now.

Lead:
{json.dumps(lead, indent=2)}

Buying signals to weigh:
- Recent funding, expansion, or product launches (positive)
- Weak marketing maturity (positive — they need help)
- No in-house marketing team / hiring marketers (positive)
- Already advanced marketing in-house (negative — they don't need us)
- Industry fit (positive if matches our typical clients)

Return JSON: {{"score": 1-10, "reason": "one sentence", "recommend_outreach": true/false}}"""

        verdict = llm_json(
            system="You are a strict B2B qualifier. Only score 7+ if there's a clear buying signal.",
            user=prompt,
            max_tokens=400,
        )
        return verdict


# --- Worker 4: Pain Researcher ------------------------------------------
class PainResearcher(BaseWorker):
    """
    Only runs on qualified leads. Builds a specific 'pain brief' that the
    Outreach Writer can use to make the email feel hand-crafted.

    In production: this would also fetch the company's website, recent
    LinkedIn posts, job listings, and analyze them.
    """
    name = "pain_researcher"

    def execute(self, task, context):
        lead = context["lead"]
        prompt = f"""Based on this enriched lead, write a 3-bullet "pain brief" — what specific
marketing problems this company likely has right now.

Lead:
{json.dumps(lead, indent=2)}

Be concrete. Don't say "they need more leads" — say "their site has no case
studies, suggesting weak proof for prospects" or similar specific observations.

Return JSON: {{"pains": ["bullet 1", "bullet 2", "bullet 3"], "hook": "the single
sharpest observation to lead the outreach with"}}"""

        brief = llm_json(
            system="You are a marketing diagnostics expert. Be specific, not generic.",
            user=prompt,
            max_tokens=600,
        )
        return brief


# --- Worker 5: Outreach Writer ------------------------------------------
class OutreachWriter(BaseWorker):
    """Takes the qualified lead + pain brief and drafts a personalized email."""
    name = "outreach_writer"

    def execute(self, task, context):
        lead = context["lead"]
        pain_brief = context["pain_brief"]
        agency_pitch = context["agency_pitch"]

        prompt = f"""Write a short, personalized cold email (under 120 words) from a marketing
agency to this prospect.

PROSPECT:
{json.dumps(lead, indent=2)}

PAIN BRIEF (what we noticed about them):
{json.dumps(pain_brief, indent=2)}

OUR AGENCY:
{agency_pitch}

RULES:
- Lead with the specific observation from "hook" — show we did research
- One clear CTA (15-min call)
- No "I hope this finds you well", no "I came across your company"
- Sound like a human, not a template

Return JSON: {{"subject": "...", "body": "...the email body..."}}"""

        draft = llm_json(
            system="You write cold emails that get replies because they feel researched, not blasted.",
            user=prompt,
            max_tokens=700,
        )
        return draft


# ===========================================================================
# ORCHESTRATOR
# ===========================================================================
class AgencyLeadGenSystem:
    """
    Coordinates the 5 workers. Funnels leads through stages, applying the
    qualifier as a gate so only the best leads get the expensive
    research + writing treatment.
    """

    def __init__(self, score_threshold=7):
        self.workers = {
            "prospect_finder": ProspectFinder(),
            "enricher": Enricher(),
            "qualifier": Qualifier(),
            "pain_researcher": PainResearcher(),
            "outreach_writer": OutreachWriter(),
        }
        self.score_threshold = score_threshold

    def run(self, icp, agency_services, agency_pitch):
        print(f"\n{'='*70}")
        print("AGENCY LEAD GEN PIPELINE")
        print(f"{'='*70}")

        # --- Stage 1: Find prospects ---
        print("\n[Stage 1] Prospect Finder — searching for companies matching ICP...")
        stage1 = self.workers["prospect_finder"].run(
            task="find prospects", context={"icp": icp}
        )
        if stage1["status"] != "success":
            return {"error": "Prospect finder failed", "details": stage1}
        companies = stage1["data"]["companies"]
        print(f"          Found {len(companies)} companies")

        # --- Stage 2: Enrich each ---
        print(f"\n[Stage 2] Enricher — enriching {len(companies)} records...")
        enriched = []
        for c in companies:
            result = self.workers["enricher"].run(task="enrich", context={"company": c})
            if result["status"] == "success":
                enriched.append(result["data"])
            else:
                print(f"          ⚠ enrichment failed for {c.get('name')}: {result['error']}")
        print(f"          Enriched {len(enriched)} records")

        # --- Stage 3: Qualify (the gate) ---
        print(f"\n[Stage 3] Qualifier — scoring {len(enriched)} leads...")
        scored = []
        for lead in enriched:
            r = self.workers["qualifier"].run(
                task="qualify",
                context={"lead": lead, "agency_services": agency_services},
            )
            if r["status"] == "success":
                lead["_score"] = r["data"]["score"]
                lead["_score_reason"] = r["data"]["reason"]
                scored.append(lead)
                print(f"          {lead['name']:<35} → {r['data']['score']}/10")

        qualified = [l for l in scored if l["_score"] >= self.score_threshold]
        print(f"\n          {len(qualified)}/{len(scored)} leads passed the {self.score_threshold}+ threshold")

        # --- Stage 4: Pain research (top leads only) ---
        print(f"\n[Stage 4] Pain Researcher — deep-diving on {len(qualified)} qualified leads...")
        for lead in qualified:
            r = self.workers["pain_researcher"].run(task="research", context={"lead": lead})
            if r["status"] == "success":
                lead["_pain_brief"] = r["data"]

        # --- Stage 5: Write outreach ---
        print(f"\n[Stage 5] Outreach Writer — drafting {len(qualified)} personalized emails...")
        for lead in qualified:
            if "_pain_brief" not in lead:
                continue
            r = self.workers["outreach_writer"].run(
                task="draft",
                context={
                    "lead": lead,
                    "pain_brief": lead["_pain_brief"],
                    "agency_pitch": agency_pitch,
                },
            )
            if r["status"] == "success":
                lead["_draft"] = r["data"]

        # --- Synthesize ---
        print(f"\n[Done] {len(qualified)} ready-to-send drafts produced.\n")
        return {
            "icp": icp,
            "total_found": len(companies),
            "total_enriched": len(enriched),
            "total_qualified": len(qualified),
            "qualified_leads": qualified,
        }


# ===========================================================================
# DEMO
# ===========================================================================
if __name__ == "__main__":
    # The agency's Ideal Customer Profile
    ICP = {
        "industries": ["SaaS", "DTC e-commerce", "B2B fintech"],
        "headcount_range": "20-200",
        "geography": "US, Canada, UK",
        "signals": ["recently funded", "hiring sales but not marketing", "weak organic presence"],
    }

    AGENCY_SERVICES = "B2B demand generation, paid acquisition, lifecycle email, SEO"
    AGENCY_PITCH = (
        "We're a 12-person agency that builds demand engines for Series A-B SaaS. "
        "Average client sees 3.2x pipeline within 6 months. Specialize in companies "
        "with strong product but weak go-to-market."
    )

    if not os.getenv("ANTHROPIC_API_KEY"):
        print("Set ANTHROPIC_API_KEY environment variable to run this.")
        print("This file is structured to run — just add the key.\n")
        print("Pipeline preview:")
        print("  ICP → ProspectFinder → Enricher → Qualifier (gate)")
        print("                                      → PainResearcher → OutreachWriter")
        raise SystemExit(0)

    system = AgencyLeadGenSystem(score_threshold=7)
    output = system.run(ICP, AGENCY_SERVICES, AGENCY_PITCH)

    # Show one finished draft
    if output.get("qualified_leads"):
        print("=" * 70)
        print("SAMPLE FINISHED DRAFT")
        print("=" * 70)
        top = output["qualified_leads"][0]
        print(f"\nTo: {top.get('decision_maker_name')} ({top.get('decision_maker_title')}) at {top['name']}")
        print(f"Score: {top['_score']}/10 — {top['_score_reason']}")
        if "_draft" in top:
            print(f"\nSubject: {top['_draft']['subject']}")
            print(f"\n{top['_draft']['body']}")
