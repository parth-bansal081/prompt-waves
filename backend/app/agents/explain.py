import json
from typing import Dict, List, Any, Optional
from pydantic import BaseModel

from app.llm import call_json, LLMUnavailable
from app.safety.guardrails import filter_output


class ExplanationOutput(BaseModel):
    summary: str
    jargon_box: Dict[str, str]


def explain(
    forecast: Dict[str, Any],
    portfolio_position: Optional[Dict[str, Any]] = None,
    language: str = "en"
) -> Dict[str, Any]:
    """
    Generate plain-language explanation of a forecast.
    """
    p_final = forecast.get("p_final", 0.5)
    direction = forecast.get("direction", "no_edge")
    thesis = forecast.get("thesis", "")
    claim_ids = forecast.get("claim_ids", [])
    risks = forecast.get("risks", [])
    
    prob_words = probability_to_words(p_final, direction)
    
    input_text = f"""
Forecast for {forecast.get('company', 'Unknown')}:
- Probability: {p_final:.0%} ({prob_words})
- Direction: {direction}
- Thesis: {thesis}
- Key claims: {', '.join(claim_ids[:5]) if claim_ids else 'None'}
- Top risks: {', '.join(risks[:3]) if risks else 'None'}
"""
    
    if portfolio_position:
        input_text += f"""
Portfolio position:
- Weight: {portfolio_position.get('weight', 0):.2%}
- Units: {portfolio_position.get('units', 0)}
- Rationale: {portfolio_position.get('rationale', '')}
"""
    
    system = """You are an investment educator explaining to a first-time investor.
Write ≤120 words at Class-10 reading level. Short sentences.
Include the probability in words (e.g., "about 6 in 10 chance").
List top 2 reasons and biggest risk.
End with the standard disclaimer footer.
Return JSON: {"summary": "...", "jargon_box": {"term": "definition", ...}}"""
    
    try:
        result = call_json(system, input_text, ExplanationOutput, tier="fast", temperature=0.3)
        summary = result.summary
        jargon_box = result.jargon_box
    except LLMUnavailable:
        summary = build_template_explanation(
            forecast, portfolio_position, prob_words
        )
        jargon_box = {
            "Nifty 50": "India's benchmark stock index of 50 large companies",
            "Volatility": "How much prices swing up and down",
            "Paper portfolio": "Simulated portfolio with no real money",
        }
    
    clean_summary, violations = filter_output(summary)
    
    # Verify numbers match forecast
    prob_str = f"{int(p_final * 100)}%"
    if prob_str not in clean_summary and f"{p_final:.0%}" not in clean_summary:
        summary = build_template_explanation(forecast, portfolio_position, prob_words)
        clean_summary, _ = filter_output(summary)
    
    return {
        "summary": clean_summary,
        "jargon_box": jargon_box,
        "footer": "Educational research on a paper portfolio. Not investment advice. Markets are risky; forecasts are probabilities and can be wrong. No real trades are made.",
        "violations": violations,
    }


def probability_to_words(p: float, direction: str) -> str:
    """Convert probability to plain words."""
    if direction == "likely_outperform":
        if p >= 0.7:
            return "about 7 in 10 chance it does better than the market"
        elif p >= 0.6:
            return "about 6 in 10 chance it does better than the market"
        else:
            return "about 5.5 in 10 chance it does better than the market"
    elif direction == "likely_underperform":
        if p <= 0.3:
            return "about 3 in 10 chance it does better than the market (likely to underperform)"
        elif p <= 0.4:
            return "about 4 in 10 chance it does better than the market (likely to underperform)"
        else:
            return "about 4.5 in 10 chance it does better than the market (slightly likely to underperform)"
    else:
        return "about a coin flip — no clear edge"


def build_template_explanation(
    forecast: Dict[str, Any],
    portfolio_position: Optional[Dict[str, Any]],
    prob_words: str
) -> str:
    """Build template-based explanation as fallback."""
    company = forecast.get("company", "this company")
    direction = forecast.get("direction", "no_edge")
    risks = forecast.get("risks", [])
    thesis = forecast.get("thesis", "")
    
    reason1 = thesis.split(".")[0] if thesis else "based on recent financial data"
    reason2 = thesis.split(".")[1].strip() if len(thesis.split(".")) > 1 else "supported by multiple data points"
    
    risk_text = risks[0] if risks else "market volatility"
    
    if portfolio_position:
        pos_text = f" The portfolio holds {portfolio_position.get('weight', 0):.1%} in this stock."
    else:
        pos_text = ""
    
    summary = (
        f"{company} has {prob_words} over the next 4 weeks.{pos_text} "
        f"Key reasons: {reason1}. {reason2}. "
        f"Biggest risk: {risk_text}. "
        f"Educational research on a paper portfolio. Not investment advice. "
        f"Markets are risky; forecasts are probabilities and can be wrong. No real trades are made."
    )
    
    return summary


def explain_hindi(english_explanation: str) -> str:
    """Translate explanation to Hindi (placeholder for Phase 5)."""
    return "[Hindi translation would appear here]"


if __name__ == "__main__":
    test_forecast = {
        "company": "RELIANCE.NS",
        "p_final": 0.62,
        "direction": "likely_outperform",
        "thesis": "Strong revenue growth. Petrochemical margins improving.",
        "claim_ids": ["cl_RELIANCE.NS_1", "cl_RELIANCE.NS_2"],
        "risks": ["Global demand slowdown", "Regulatory changes"],
    }
    
    result = explain(test_forecast)
    print(json.dumps(result, indent=2))