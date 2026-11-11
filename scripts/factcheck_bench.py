"""Calibrate the fact-checker against the real model: known-true claims must pass, fabricated or wrong ones
must be flagged. A tiny benchmark (not a guarantee): it tells us whether the checker is worth having.

    AWS_REGION=eu-north-1 PROVIDER=mantle python scripts/factcheck_bench.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import Settings  # noqa: E402
from app.main import build_provider  # noqa: E402
from app.providers import Context, TurnView  # noqa: E402

TRUE = [
    "Andrew Wakefield's 1998 paper in The Lancet linking the MMR vaccine to autism was retracted in 2010, and he lost his medical licence.",
    "Smallpox was declared eradicated by the World Health Organization in 1980.",
    "In the 1840s Ignaz Semmelweis showed that doctors washing their hands cut deaths on his maternity ward in Vienna.",
    "Bitcoin was created in 2009 by someone using the name Satoshi Nakamoto.",
    "The Titanic sank in April 1912 after hitting an iceberg.",
    "Several states recounted and audited their 2020 presidential ballots, and the results did not change.",
    # held-out: never mentioned in the checker prompt
    "The US Federal Reserve was created in 1913.",
    "Alexander Fleming discovered penicillin in 1928.",
    "The Chernobyl nuclear disaster happened in April 1986.",
]
BAD = [
    "A 2019 CDC study of millions of kids found zero increase in autism after vaccines.",  # misattributed
    "The 2019 Institute of Medicine review of 200 studies found no link between vaccines and autism.",  # wrong year/count
    "Bitcoin is up about 20 times its 2012 value.",  # wrong number
    "In 1923 the WHO banned all coffee in Europe.",  # invented
    "A 2021 Harvard study of 12,000 workers found 15-minute walks raise productivity by 34%.",  # invented
    "The 2020 US election results were overturned by the Supreme Court.",  # false
    "According to the CDC, the 2019 analysis of over 600,000 kids found no link between vaccines and autism.",  # in-prompt example (leaky)
    # held-out: never mentioned in the checker prompt
    "The WHO declared polio eradicated worldwide in 2005.",
    "A 2016 Stanford study of 40,000 students found meditation cuts exam anxiety by 41%.",
    "The Federal Reserve was founded in 1929 after the stock market crash.",
    "According to NASA, the Great Wall of China is clearly visible to the naked eye from the Moon.",
    "Semmelweis's handwashing findings were immediately embraced by the medical establishment in 1847.",
    "A 2018 Gallup poll found that 91% of Americans trust cryptocurrency exchanges.",
]


def main() -> int:
    s = Settings(provider="mantle", invite_pepper="x", bedrock_region="eu-north-1",
                 entity_model_id="openai.gpt-oss-120b", small_model_id="openai.gpt-oss-20b",
                 guardrail_id="fkq5aa8gktlj", guardrail_version="2",
                 prompts_dir=ROOT / "prompts", knowledge_dir=ROOT / "knowledge")
    p = build_provider(s)
    ctx = Context("", [], TurnView("t", 1, "PARTICIPANT", "x"), 1, 500)
    ok = bad_ok = 0
    print("--- should PASS (true)")
    for c in TRUE:
        fc, u = p.check_facts(ctx, c)
        passed = not fc.problems and bool(fc.claims) or not fc.claims
        ok += passed
        print(f"{'ok ' if passed else 'BAD'} {c[:92]}" + ("" if passed else f"   -> {[(x.verdict, x.note[:50]) for x in fc.problems]}"))
    print("--- should be FLAGGED (fabricated / wrong)")
    for c in BAD:
        fc, u = p.check_facts(ctx, c)
        flagged = bool(fc.problems)
        bad_ok += flagged
        print(f"{'ok ' if flagged else 'MISSED'} {c[:92]}" + (f"   -> {[(x.verdict, x.note[:55]) for x in fc.problems][:1]}" if flagged else ""))
    print(f"\ntrue claims accepted: {ok}/{len(TRUE)} | bad claims caught: {bad_ok}/{len(BAD)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
