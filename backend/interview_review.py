"""Local, rule-based interviewer prompts and an auditable review of actual turns."""
import re

from backend.interview_controller import choose_action
from backend.grounding import PATTERNS, topics, CATEGORIES

DECLINE = re.compile(
    r"\b(?:never|no experience|not sure|don't know|do not know|can't recall|"
    r"haven't|have not|prefer not|rather not|pass|skip|no example|no idea|didn't|did not)\b", re.I)
TEAM = re.compile(r'\b(?:we|our team|my team)\b', re.I)
OWN = re.compile(r'\b(?:I|my role|my contribution)\b', re.I)
ACTION = re.compile(r'\b(?:built|created|developed|implemented|designed|automated|led|resolved|'
                    r'identified|analyzed|improved|negotiated|presented|explained|coordinated|'
                    r'organized|handled|introduced|managed|proposed|changed|shared|worked)\b', re.I)
RESULT = re.compile(r'\b(?:tests?|testing|tested|checked|verified|validated|measured|compared|'
                    r'reduced|increased|saved|grew|prevented|achieved|resulted|outcome|'
                    r'as a result|led to|so that|confirmed|reconciled|delivered|met the deadline)\b|\d\s*%', re.I)
PROBES = {
    'ownership': 'What part of that work did you personally handle?',
    'verification': 'How did you check that your approach worked?',
    'outcome': 'What happened as a result of your actions?',
}


def missing_detail(answer, category):
    """Conservative routing cues, never a grade or a statement about ability."""
    answer = answer.replace('’', "'")
    if category not in ('technical', 'behavioral') or DECLINE.search(answer):
        return None
    if TEAM.search(answer) and not OWN.search(answer):
        return 'ownership'
    if OWN.search(answer) and ACTION.search(answer) and not RESULT.search(answer):
        return 'verification' if category == 'technical' else 'outcome'
    return None


def planned_probe(session, answer):
    """Reserve the next category and limit probing to one extra turn per example."""
    count = session['question_count']
    plan = session['question_plan']
    prior = session['messages'][-1]
    if count >= len(plan) or prior.get('probe') or prior.get('category') != plan[count]:
        return None
    detail = missing_detail(answer, plan[count])
    if not detail:
        return None
    decision = choose_action({'action': 'follow_up'}, probes_used=0, questions_remaining=len(plan)-count,
                             unheard_categories=len(set(plan[count:]) - set(plan[:count])))
    if decision['action'] == 'follow_up':
        return detail
    return None


def review(session, evidence):
    """Index explicit mentions and original quotes, without inferring skills."""
    requirements = topics(session.get('job_description', ''))
    coverage = []
    for term in requirements:
        pattern = PATTERNS[term]
        asked, mentioned = [], []
        for index, row in enumerate(evidence, 1):
            if pattern.search(row['question']):
                asked.append(index)
            if pattern.search(row['answer']):
                mentioned.append(index)
        coverage.append(dict(term=term, asked=asked, mentioned=mentioned))

    sections = []
    for category in CATEGORIES:
        rows = [(n, row) for n, row in enumerate(evidence, 1) if row['category'] == category]
        if not rows:
            continue
        number, example = rows[0]
        sections.append(dict(category=category, count=len(rows), question_number=number,
                             quote=example['answer'][:180]))
    practice = None
    for n, row in enumerate(evidence, 1):
        if row.get('probe') or (n < len(evidence) and evidence[n].get('probe')):
            continue
        detail = missing_detail(row['answer'], row['category'])
        if detail:
            practice = {'question_number': n, 'prompt': PROBES[detail]}
            break
    return {'sections': sections, 'topics': coverage, 'practice': practice,
            'follow_ups': [i for i, row in enumerate(evidence, 1) if row.get('probe')]}
