"""Low-latency voice questions selected from local prompts and document evidence."""
from backend.interview_review import PROBES, RESULT, planned_probe, DECLINE
from backend.grounding import source_chunks, role_plan
from backend.interview_memory import conflicts, select_focus, OBSERVER
from backend.role_plan import excerpts, term_pattern
from backend.reliable_turns import repeated
from backend import experience, practice_cases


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


def clarification(session, answer):
    """Ask once, using exact conflicting excerpts without reading claims aloud."""
    category = session['question_plan'][session['question_count']]
    previous = session['messages'][-1]
    if session.get('experience_plan') and category != previous.get('category'):
        return None  # The controller reserves a slot before crossing sections.
    scenario_slot = (session.get("experience_plan") and category == "scenario"
                     and previous.get("category") == "scenario")
    if previous.get('probe') or (category not in ('technical', 'behavioral') and not scenario_slot):
        return None
    plan = role_plan(session)
    for flag in conflicts(session, plan, answer):
        if flag['asked'] or flag.get('corrected') or flag['answer_number'] != session['question_count']:
            continue
        term = flag['term']
        origin = 'your resume' if flag['source'] == 'RESUME' else 'your answer to question ' + flag['source'][1:]
        if flag.get('metric'):
            question = (f"Thinking back to {origin}, what did the two {flag['metric']} figures measure, "
                        "and were the conditions the same?")
        elif term and session.get("experience_plan"):
            question = (f"Thinking back to {origin}, what experience, if any, have you had with {term} yourself?")
        elif term:
            question = (f'You mentioned no experience with {term}, while {origin} suggests some use. '
                        f'What exposure, if any, have you had to {term}?')
        else:
            question = (f'To help me understand how this example relates to {origin}, '
                        'which responsibilities, if any, did you handle yourself?')
        if repeated(question, session['messages']):
            continue
        item = next((x for x in plan if x['term'] == term), None)
        sources = excerpts(session['job_description'], item) if item else session['messages'][-1].get('sources', [])
        job = [s for s in sources if s['id'].startswith('JD-')]
        return dict(content=question, category=category, probe='clarification', clarifies=flag['key'],
                    kind='grounded', generation_method='guided_clarification',
                    sources=(job or [{'id':'JD-1', 'text':session['job_description'][:450]}]) + [
                        {'id':flag['source'] + '-CLAIM', 'text':flag['quote']},
                        {'id':f"ANSWER-Q{flag['answer_number']}", 'text':flag['answer_quote']}])


def anticipated_question(session):
    """One speculative audio cache key. Never send it to the candidate directly."""
    previous = session["messages"][-1]
    category = session["question_plan"][session["question_count"]]
    if (session.get("experience_plan") and category == previous.get("category")
            and not previous.get("probe") and category in ("technical", "behavioral")):
        key = "verification" if category == "technical" else "ownership"
        prompt = experience.PROBES[key]
        if not repeated(prompt, session["messages"]):
            return prompt
    return quick_question(session, "")["content"]


def probe_question(session, answer):
    """One non-repeating clarification or targeted follow-up, if warranted."""
    category = session['question_plan'][session['question_count']]
    history = session['messages']
    clarify = clarification(session, answer)
    if clarify:
        return clarify
    if session.get('experience_plan'):
        probe, prompt = experience.probe_for(session, answer) or (None, None)
    else:
        probe = planned_probe(session, answer)
        prompt = PROBES.get(probe)
    if probe and not repeated(prompt, history):
        # A follow-up still concerns the prior question, not the next topic.
        previous = [s for s in history[-1].get('sources', []) if s['id'].startswith('JD-')]
        sources = source_chunks(session, answer)
        if previous:
            sources = previous + [s for s in sources if not s['id'].startswith('JD-')]
        return dict(content=prompt, category=category, sources=sources,
                    kind='hypothetical' if category == 'scenario' or prompt.startswith('Suppose') else 'grounded',
                    probe=probe, generation_method='guided_follow_up')


def quick_question(session, answer):
    category = session['question_plan'][session['question_count']]
    adaptive = session.get('experience_plan')
    if category == 'hr' and (not adaptive or 'hr' in session['question_plan'][:session['question_count']]):
        from backend.live_interviewer import grounded_question
        return grounded_question(session, answer)
    history = session['messages']
    probe = probe_question(session, answer)
    if probe:
        return probe
    jd = session['job_description']
    plan = role_plan(session)
    focus = select_focus(session, plan, answer)
    if adaptive:
        level = experience.depth(session, answer)
        question, item = experience.planned_question(session, answer, focus, level)
        if not repeated(question, history):
            case = practice_cases.select(session, item) if category == "technical" else None
            info = {"knowledge": case.reference(level)} if case and case.covers(question) else {}
            return dict(content=question, category=category, depth=level,
                        kind='hypothetical' if category == 'scenario' else 'grounded',
                        sources=source_chunks(session, answer, item), generation_method='quick_guided', **info)
    sources = source_chunks(session, answer, focus)
    topic = focus['term'] if focus else 'a key responsibility in this role'
    prompts = [q.format(topic) for q in PROMPTS[category]]
    task = f"{focus['verb']} {topic}" if focus and focus['verb'] else None
    if not focus and category == 'technical':
        prompts[0] = 'How would you verify the quality of your work in this role?'
    if focus and category == 'behavioral':
        prompts[0] = f'Can you share an example of explaining a decision about {topic} to a colleague?'
        prompts[1] = f'Can you share a past example of managing priorities relevant to {topic}?'
        if OBSERVER.search(answer) or DECLINE.search(answer):
            prompts.insert(0, f'What have you learned from others that could help you {task or "work on " + topic}?')
    if focus and category == 'scenario':
        prompts[1] = f'Imagine two colleagues disagree about {topic}. How would you help them reach a decision?'
        prompts[2] = f'Suppose a deadline changes while you are working on {topic}. What would you prioritize?'
        if task:
            prompts[0] = f'Suppose you need to {task} with incomplete information. What would you check first?'
    if category == 'technical':
        if RESULT.search(answer):
            prompts.append(prompts.pop(0))
        if topic in TECHNICAL:
            prompts.insert(0, TECHNICAL[topic])
        elif task:
            prompts.insert(0, f'How would you {task} and check the quality of your work?')
        if not focus and plan:
            prompts = [
                'How would you approach learning an unfamiliar task for this role?',
                'What similar skill could you draw on while you learn?',
                'How would you decide when to ask a colleague for help?',
                'What would a useful first practice exercise look like?',
                'How would you check your progress as you learn?']
        elif DECLINE.search(answer):
            prompts.insert(0, f'If you were new to {topic}, what would you learn first?')
    question = next((q for q in prompts if not repeated(q, history)), None)
    if not question:
        # A mixed model/guided session can already contain all template prompts.
        from backend.reliable_turns import FALLBACKS
        question = next((q for q in FALLBACKS[category] if not repeated(q, history)), None)
        if not question:
            raise RuntimeError('No unused guided question remains for this category')
    if focus and term_pattern(topic).search(question):
        sources = excerpts(jd, focus) + [s for s in sources if not s['id'].startswith('JD-')]
    return dict(content=question, category=category, sources=sources,
                kind='hypothetical' if category=='scenario' else 'grounded',
                generation_method='quick_guided')
