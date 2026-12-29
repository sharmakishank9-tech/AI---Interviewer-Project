"""Evaluate a completed answer locally. Cues guide practice, never hiring."""
import re

from backend import experience, technical_review


def evaluate(session, answer):
    current = session["messages"][-1]
    question = experience.assessment_question(session)
    if question["category"] == "hr":
        return dict(signal="preference", note="Recorded the candidate's preference for review.")
    code, note = experience.assess(question, answer)
    result = dict(signal=code, note=note)
    if current is not question:
        result["responds_to"] = session["question_count"] - 1
    if code in {"mechanism", "check_claim", "missing_mechanism"}:
        concept, _ = technical_review.inspect(question, answer)
        result.update(reference_key=concept.key, topic=concept.topic, reference=concept.reference)
    # Use an actual sentence when a single sentence explains the cue. Otherwise
    # keep the full answer in the transcript and label the excerpt as context.
    if code != "unassessed":
        for sentence in re.split(r"(?<=[.!?])\s+", answer):
            if sentence and len(sentence) <= 240 and experience.assess(question, sentence)[0] == code:
                result["quote"] = sentence
                break
    return result
