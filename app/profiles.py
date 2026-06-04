"""Reader profiles — the personalization contract for the weekly PDF (Phase 3).

This LOCKS the structured questionnaire from NEXT_STEPS §9 as code so the weekly
generator's input contract matches what real signups will later produce (Phase 2),
and synthetic profiles can't drift from reality. Business edition first (§3 build
sequence is business-first); the tech questionnaire is stubbed for later.

A profile is a plain dict keyed by question id. `validate_profile` enforces the
option sets; `profile_brief` renders a profile into the compact natural-language
block the generator is conditioned on; `category_weights` turns the Q4 answer into
a weighting over the existing business `VALID_CATEGORIES` (the personalization lever
plugs straight into infra we already have — see NEXT_STEPS §9 note).

No DB, no network — pure data + pure functions, unit-tested in tests/test_weekly.py.
"""
from __future__ import annotations

# --- Business / "AI for Professionals" questionnaire (NEXT_STEPS §9) ----------
# Each entry: question id -> (cardinality, {option_key: human_label}).
# "single" = exactly one; "single_optional" = zero or one; "multi" = one or more
# (Q2 is capped at 2 by MAX_GOALS, enforced in validate_profile).
BUSINESS_QUESTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "role": ("single", {
        "founder_exec": "Founder / executive",
        "product": "Product",
        "eng_lead": "Engineering / technical lead",
        "sales": "Sales / business development",
        "marketing": "Marketing",
        "operations": "Operations",
        "strategy": "Strategy / consulting",
        "finance_legal": "Finance / legal",
        "other": "Other",
    }),
    "goals": ("multi", {
        "stay_conversant": "Stay conversant",
        "use_in_work": "Use AI in my own work",
        "strategic_calls": "Make strategic / buying calls",
        "lead_adoption": "Lead my team's AI adoption",
        "spot_opportunities": "Spot opportunities / threats",
    }),
    # Sets the jargon level the generator writes at.
    "depth": ("single", {
        "new": "New to it",
        "consumer": "Use consumer tools",
        "comfortable": "Comfortable, use several",
        "power": "Power user, go technical",
    }),
    # Maps 1:1 to the business VALID_CATEGORIES (see CATEGORY_FOR_INTEREST).
    "interests": ("multi", {
        "launches": "Product / feature launches",
        "industry": "Industry & funding moves",
        "adoption": "Real adoption case studies",
        "policy": "Policy / regulation",
        "how_to": "Practical how-to-use-it",
        "analysis": "Big-picture analysis",
    }),
    "industry": ("single_optional", {
        "saas_tech": "SaaS / tech",
        "finance": "Finance",
        "healthcare": "Healthcare",
        "retail_cpg": "Retail / CPG",
        "media_marketing": "Media / marketing",
        "manufacturing": "Manufacturing / logistics",
        "professional_services": "Professional services",
        "public_sector": "Public sector",
        "other": "Other",
    }),
}

# --- Tech / "Deep Tech" questionnaire (NEXT_STEPS §9) -------------------------
# Captured at signup for the tech edition. (The tech WEEKLY generator is deferred —
# business-first per §12 — but signup must capture the profile now.)
TECH_QUESTIONS: dict[str, tuple[str, dict[str, str]]] = {
    "role": ("single", {
        "researcher": "Researcher / scientist",
        "ml_engineer": "ML engineer",
        "swe": "SWE building with AI",
        "tech_founder": "Technical founder",
        "student": "Student / learner",
        "enthusiast": "Enthusiast",
    }),
    "subfields": ("multi", {  # the main lever
        "llms_nlp": "LLMs / NLP",
        "vision": "Vision",
        "rl": "RL",
        "multimodal": "Multimodal",
        "agents": "Agents / tool-use",
        "rag": "RAG / retrieval",
        "training": "Training & optimization",
        "interp_safety": "Interpretability / safety",
        "inference_systems": "Inference / serving / systems",
        "robotics": "Robotics",
    }),
    "depth": ("single", {
        "high_level": "High-level current",
        "deep": "Deep technical detail",
    }),
    "stack": ("multi", {
        "pytorch": "PyTorch",
        "jax": "JAX",
        "hf": "HF Transformers",
        "vllm": "vLLM / inference",
        "langchain": "LangChain / LlamaIndex",
        "local_models": "local models",
        "api": "OpenAI / Anthropic APIs",
    }),
    "wants": ("multi", {
        "model_releases": "Model releases",
        "papers": "Papers / methods",
        "oss": "OSS tools / repos",
        "benchmarks": "Benchmarks / evals",
        "safety": "Safety / alignment",
        "applied": "Applied engineering",
    }),
}

# Questionnaire per edition, and any "pick ≤N" caps on multi-selects (qid -> max).
QUESTIONS_BY_EDITION: dict[str, dict[str, tuple[str, dict[str, str]]]] = {
    "business": BUSINESS_QUESTIONS,
    "tech": TECH_QUESTIONS,
}
EDITIONS = tuple(QUESTIONS_BY_EDITION)
MAX_SELECT: dict[str, dict[str, int]] = {
    "business": {"goals": 2},  # Q2 "pick ≤2"
    "tech": {},
}

MAX_GOALS = 2  # back-compat alias; business Q2 cap (see MAX_SELECT)

# Q4 interest option -> the business pipeline's category tag (pipeline_business.VALID_CATEGORIES).
CATEGORY_FOR_INTEREST: dict[str, str] = {
    "launches": "Launch",
    "industry": "Industry",
    "adoption": "Adoption",
    "policy": "Policy",
    "how_to": "Productivity",
    "analysis": "Analysis",
}

# How the depth answer instructs the generator's register.
DEPTH_GUIDANCE: dict[str, str] = {
    "new": "New to AI — explain plainly, expand any acronym on first use, no jargon, "
           "focus on what it means in practice.",
    "consumer": "Uses consumer AI tools (ChatGPT/Copilot) — assume product familiarity "
                "but not technical depth; keep it concrete.",
    "comfortable": "Comfortable, uses several tools — can handle product/industry specifics "
                   "and light technical terms without hand-holding.",
    "power": "Power user — go technical where it adds signal (model names, benchmarks, "
             "architecture), skip the basics.",
}

# Selected interest categories get this multiplier when the generator decides what to
# feature; unselected stay at 1.0 (still eligible, just not boosted).
SELECTED_CATEGORY_WEIGHT = 2.0
UNSELECTED_CATEGORY_WEIGHT = 1.0


class ProfileError(ValueError):
    """A profile dict that doesn't satisfy the questionnaire contract."""


def validate_profile(profile: dict, edition: str = "business") -> dict:
    """Return a normalized copy of `profile` or raise ProfileError. Enforces the
    edition's option sets, cardinality (single vs multi), any "pick ≤N" caps
    (MAX_SELECT), and that required questions are answered (optionals may be absent).
    Unknown keys are rejected so a typo'd field can't silently personalize nothing."""
    if edition not in QUESTIONS_BY_EDITION:
        raise ProfileError(f"unknown edition {edition!r}; expected one of {EDITIONS}")
    spec = QUESTIONS_BY_EDITION[edition]
    caps = MAX_SELECT.get(edition, {})
    unknown = set(profile) - set(spec)
    if unknown:
        raise ProfileError(f"unknown profile keys: {sorted(unknown)}")

    out: dict = {}
    for qid, (card, options) in spec.items():
        val = profile.get(qid)
        if card in ("single", "single_optional"):
            if val in (None, ""):
                if card == "single":
                    raise ProfileError(f"{qid!r} is required (single-select)")
                out[qid] = None
                continue
            if val not in options:
                raise ProfileError(f"{qid!r}={val!r} is not a valid option")
            out[qid] = val
        else:  # multi
            vals = list(val or [])
            if not vals:
                raise ProfileError(f"{qid!r} requires at least one selection")
            bad = [v for v in vals if v not in options]
            if bad:
                raise ProfileError(f"{qid!r} has invalid options: {bad}")
            cap = caps.get(qid)
            if cap and len(vals) > cap:
                raise ProfileError(f"{qid!r} allows at most {cap}, got {len(vals)}")
            # de-dupe, preserve order
            seen: set[str] = set()
            out[qid] = [v for v in vals if not (v in seen or seen.add(v))]
    return out


def questionnaire(edition: str) -> list[dict]:
    """Frontend-friendly description of an edition's questionnaire — the signup form
    renders from this, so the form and validation can never drift apart."""
    if edition not in QUESTIONS_BY_EDITION:
        raise ProfileError(f"unknown edition {edition!r}; expected one of {EDITIONS}")
    caps = MAX_SELECT.get(edition, {})
    return [
        {"id": qid, "type": card, "max_select": caps.get(qid),
         "options": [{"key": k, "label": v} for k, v in options.items()]}
        for qid, (card, options) in QUESTIONS_BY_EDITION[edition].items()
    ]


def category_weights(profile: dict) -> dict[str, float]:
    """Map a validated profile's Q4 interests onto a weight per business category.
    Selected categories are boosted; everything else stays at the baseline so a
    quiet week in a preferred category still surfaces the best of what happened."""
    selected = {CATEGORY_FOR_INTEREST[i] for i in profile.get("interests", [])
                if i in CATEGORY_FOR_INTEREST}
    return {
        cat: (SELECTED_CATEGORY_WEIGHT if cat in selected else UNSELECTED_CATEGORY_WEIGHT)
        for cat in CATEGORY_FOR_INTEREST.values()
    }


def _labels(qid: str, keys) -> str:
    options = BUSINESS_QUESTIONS[qid][1]
    if isinstance(keys, str):
        keys = [keys]
    return ", ".join(options[k] for k in keys if k in options)


def profile_brief(profile: dict) -> str:
    """Render a validated profile into the compact natural-language block the
    generator is conditioned on. Deterministic (no LLM) so it's safe to log and to
    use as a swap-test key."""
    parts = [
        f"Role: {_labels('role', profile['role'])}",
        f"Goals: {_labels('goals', profile.get('goals', []))}",
        f"Fluency: {DEPTH_GUIDANCE[profile['depth']]}",
        f"Most wants: {_labels('interests', profile.get('interests', []))}",
    ]
    if profile.get("industry"):
        parts.append(f"Industry: {_labels('industry', profile['industry'])}")
    return "\n".join(parts)


# --- Synthetic profiles (NEXT_STEPS §5.1 / EXECUTION_PLAN 3.4) ----------------
# Deliberately contrasting, to stress personalization in the swap test (§10.3).
# Each validates against BUSINESS_QUESTIONS. Keep 4-6.
SYNTHETIC_BUSINESS_PROFILES: dict[str, dict] = {
    "sales_low_fluency": {
        "role": "sales", "goals": ["stay_conversant", "spot_opportunities"],
        "depth": "new", "interests": ["launches", "industry", "analysis"],
        "industry": "saas_tech",
    },
    "founder_strategic": {
        "role": "founder_exec", "goals": ["strategic_calls", "spot_opportunities"],
        "depth": "comfortable", "interests": ["industry", "adoption", "analysis", "policy"],
        "industry": "finance",
    },
    "product_power_user": {
        "role": "product", "goals": ["use_in_work", "lead_adoption"],
        "depth": "power", "interests": ["launches", "adoption", "how_to"],
        "industry": "saas_tech",
    },
    "ops_healthcare": {
        "role": "operations", "goals": ["use_in_work", "lead_adoption"],
        "depth": "consumer", "interests": ["adoption", "how_to", "policy"],
        "industry": "healthcare",
    },
    "marketing_lead": {
        "role": "marketing", "goals": ["use_in_work", "stay_conversant"],
        "depth": "comfortable", "interests": ["launches", "how_to", "analysis"],
        "industry": "media_marketing",
    },
    "strategy_consultant": {
        "role": "strategy", "goals": ["strategic_calls", "stay_conversant"],
        "depth": "comfortable", "interests": ["industry", "policy", "analysis", "adoption"],
        "industry": "professional_services",
    },
}
