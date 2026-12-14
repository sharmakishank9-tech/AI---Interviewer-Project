"""Low-latency voice questions selected from local prompts and document evidence."""
import re
from backend.grounding import source_chunks
from backend.reliable_turns import repeated


PROMPTS = {
    'technical': [
        'How would you check the quality of your work on {}?',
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
    topics = ['forecasting', 'SQL', 'budgeting', 'variance analysis', 'risk management',
              'financial modeling', 'reporting', 'Python', 'APIs', 'testing', 'data pipelines',
              'reconciliation', 'customer service', 'sales', 'recruiting', 'project management']
    matches = [t for t in topics if re.search(r'\b'+re.escape(t)+r'\b', jd, re.I)]
    def priority(topic):
        term = topic.lower()
        return (any(term in m['content'].lower() for m in history if m['role']=='assistant'),
                term not in answer.lower(), term not in session['resume'].lower())
    topic = min(matches, key=priority) if matches else 'the work described in this role'
    prompts = [q.format(topic) for q in PROMPTS[category]]
    if (category == 'technical' and history[-1].get('category') == 'technical'
            and re.search(r'\b(?:built|created|developed|implemented|designed|automated)\b', answer, re.I)
            and not re.search(r'\b(?:never|not|tests?|testing|tested|checked|verified|validated|measured|compared)\b|n[\x27\u2019]t\b', answer, re.I)):
        prompts.insert(0, 'How did you check that your approach worked?')
    question = next(q for q in prompts if not repeated(q, history))
    if matches and topic in question:
        start = jd.lower().index(topic.lower())
        index = start // 450
        sources = [dict(id=f'JD-{index+1}', text=jd[index*450:(index+1)*450])] + [
            s for s in sources if not s['id'].startswith('JD-')]
    return dict(content=question, category=category, sources=sources,
                kind='hypothetical' if category=='scenario' else 'grounded',
                generation_method='quick_guided')
