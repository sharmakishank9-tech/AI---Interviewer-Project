"""Low-latency voice questions selected from local prompts and document evidence."""
from backend.interview_review import PROBES, RESULT, planned_probe, DECLINE
from backend.grounding import source_chunks, PATTERNS, topics, topic_sources
from backend.reliable_turns import repeated


TECHNICAL = {
    'SQL': 'How would you find out why a SQL join doubled the number of orders in a report?',
    'Python': 'How would you diagnose a Python script that slows down as the input grows?',
    'forecasting': 'How would you distinguish a change in demand from a seasonal pattern when forecasting?',
    'variance analysis': 'In variance analysis, how would you separate a price change from a change in volume?',
    'budgeting': 'Which assumption would you challenge first when budgeting with uncertain revenue?',
    'Excel': 'How would you trace an unexpected total across several linked Excel sheets?',
    'Power BI': 'How would you investigate a Power BI total that changes unexpectedly under a filter?',
    'reconciliation': 'During reconciliation, how would you distinguish a timing difference from a missing entry?',
    'Spark': 'How would you investigate a Spark job where one task takes much longer than the others?',
    'Kubernetes': 'Where would you start investigating a Kubernetes deployment that keeps restarting?',
    'ETL': 'How would you make an ETL job safe to rerun after a partial failure?',
    'APIs': 'How would you design APIs to handle a client retrying the same request?',
    'customer service': 'How would you prioritize several urgent customer service requests arriving at once?',
    'sales': 'Which sales pipeline signal would you use to spot a deal at risk?',
    'recruiting': 'How would you check whether a recruiting channel is reaching qualified applicants?',
}

PROMPTS = {
    'technical': [
        'How would you verify the quality of the results when working on {}?',
        'Which trade-off matters most when working on {}?',
        'How would you troubleshoot an unexpected result in {}?',
        'What would you automate first in {}?',
        'Which inputs are essential for {}?'],
    'behavioral': [
        'Can you describe a time you explained a difficult decision about {}?',
        'How have you handled competing priorities at work?',
        'Tell me about a time feedback changed your approach?',
        'Can you give an example of resolving a disagreement on a team?',
        'When have you taken ownership of a mistake?'],
    'scenario': [
        'Suppose information needed for {} is incomplete. What would you do first?',
        'Imagine two teams disagree on a deadline. How would you respond?',
        'Suppose a key requirement changes halfway through a project. What would you revisit?',
        'Imagine a quality check fails before delivery. How would you handle it?',
        'Suppose resources are cut in half. How would you prioritize the remaining work?'],
}


def quick_question(session, answer):
    category = session['question_plan'][session['question_count']]
    if category == 'hr':
        from backend.live_interviewer import grounded_question
        return grounded_question(session, answer)
    history = session['messages']
    sources = source_chunks(session, answer)
    jd = session['job_description']
    matches = topics(jd)
    probe = planned_probe(session, answer)
    if probe and not repeated(PROBES[probe], history):
        return dict(content=PROBES[probe], category=category, sources=sources,
                    kind='grounded', probe=probe, generation_method='guided_follow_up')

    def priority(topic):
        search = PATTERNS[topic].search
        return (any(search(m['content']) for m in history if m['role'] == 'assistant'),
                not search(answer), not search(session['resume']))

    topic = min(matches, key=priority) if matches else 'a key responsibility in this role'
    prompts = [q.format(topic) for q in PROMPTS[category]]
    if not matches and category == 'technical':
        prompts[0] = 'How would you verify the quality of your work in this role?'
    if category == 'technical':
        if RESULT.search(answer):
            prompts.append(prompts.pop(0))
        if topic in TECHNICAL:
            prompts.insert(0, TECHNICAL[topic])
        if DECLINE.search(answer):
            prompts.insert(0, f'If you were new to {topic}, what would you learn first?')
    question = next((q for q in prompts if not repeated(q, history)), None)
    if not question:
        # A mixed model/guided session can already contain all template prompts.
        from backend.reliable_turns import FALLBACKS
        question = next((q for q in FALLBACKS[category] if not repeated(q, history)), None)
        if not question:
            raise RuntimeError('No unused guided question remains for this category')
    if matches and PATTERNS[topic].search(question):
        sources = topic_sources(jd, topic) + [s for s in sources if not s['id'].startswith('JD-')]
    return dict(content=question, category=category, sources=sources,
                kind='hypothetical' if category=='scenario' else 'grounded',
                generation_method='quick_guided')
