"""Run reproducible, local guided interviews with no real candidate records."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.live_interviewer import Store, create_session, answer_events, report
from backend.quick_questions import quick_question
from backend.reliable_turns import repeated
from backend.role_plan import term_pattern

FIXTURE = Path(__file__).resolve().parents[1] / 'tests/fixtures/interview_roles.psv'


def roles():
    with FIXTURE.open(encoding='utf-8') as file:
        return list(csv.DictReader(file, delimiter='|'))


def interview(store, config, answers):
    session = create_session({**config, 'question_limit':len(answers)})
    store.put(session)
    for number, answer in enumerate(answers, 1):
        session = list(answer_events(store, session['id'], answer, grounded_provider=quick_question,
                                     expected_turn=number, expected_version=session.get('version', 0),
                                     request_id=str(number), voice_mode='quick'))[-1]['session']
    return session, report(session)


def benchmark():
    cases = roles()
    if len({row['role'] for row in cases}) != len(cases) or len(cases) < 100:
        raise ValueError('Need at least 100 distinct roles')
    scripts, failures, seen, total, anchored = {}, [], 0, 0, 0
    with TemporaryDirectory() as directory:
        store = Store(Path(directory)/'synthetic.db')
        for row in cases:
            role, jd = row['role'], row['job_description']
            session, result = interview(store, dict(role=role, job_description=jd, experience='3', target_level='senior',
                                                    resume='Assisted in relevant projects.'),
                                        ['I observed the process.']*8)
            questions = [q for q in session['messages'] if q.get('category')]
            script = tuple(q['content'] for q in questions)
            issues = []
            if session['status'] != 'completed' or result['answered_questions'] != 8:
                issues.append('incomplete')
            if [q['category'] for q in questions] != session['question_plan']:
                issues.append('category mismatch')
            if script in scripts:
                issues.append('same script as ' + scripts[script])
            scripts[script] = role
            if not any(term_pattern(row['expected']).search(q) for q in script):
                issues.append('missing anchor ' + row['expected'])
            else:
                anchored += 1
            for i, q in enumerate(questions):
                if repeated(q['content'], questions[:i]):
                    issues.append(f'repeat Q{i+1}')
                sources = ''.join(s['text'] for s in q['sources'] if s['id'].startswith('JD-'))
                if not sources or sources not in jd:
                    issues.append(f'bad JD reference Q{i+1}')
                for item in session['role_plan']:
                    pattern = term_pattern(item['term'])
                    if pattern.search(q['content']) and not pattern.search(sources):
                        issues.append(f"missing evidence for {item['term']} Q{i+1}")
            rows = result['review']['topics']
            seen += sum(bool(r['asked']) for r in rows)
            total += len(rows)
            if issues:
                failures.append(dict(role=role, issues=issues))
    return dict(roles=len(cases), industries=len({row['industry'] for row in cases}),
                distinct_scripts=len(scripts), expected_anchor_present=anchored,
                extracted_topics=total, topics_in_questions=seen, failures=failures)


if __name__ == '__main__':
    summary = benchmark()
    print(json.dumps(summary, indent=2))
    raise SystemExit(bool(summary['failures']))
