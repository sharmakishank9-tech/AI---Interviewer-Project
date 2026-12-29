"""Reproduce the Full-Stack Developer pilot. Uses only synthetic text and local Ollama."""
import json
import time
import urllib.request
from pathlib import Path
from unittest.mock import patch

from backend.live_interviewer import create_session, voice_question
from backend.quick_questions import quick_question

# Original synthetic cases inspired by the employer links in the team brief.
CASES = [
    ("Capco", "Build accessible React interfaces. Integrate Java APIs. Test authentication and monitor production performance.",
     "I connected a React form to a Java service.", "I checked how the form handled an expired session and verified the error message."),
    ("Factored", "Build React dashboards. Develop Python APIs. Optimize PostgreSQL queries and automate integration testing.",
     "I maintained a dashboard in Python and React.", "I compared the dashboard results with the original database records and tested empty responses."),
    ("Ashley Digital", "Build React interfaces. Design Node.js APIs. Handle retries in order processing and maintain MongoDB schemas.",
     "I worked on an order history screen.", "I tested submitting the same order twice and verified the final record count.")
]


def follow_up_controls():
    rows = []
    for source, jd, resume, _ in CASES:
        for answer, expected in (
            ('We implemented the feature as a team.', 'ownership'),
            ('I implemented the feature.', 'verification'),
        ):
            s = create_session(dict(role='Full-Stack Developer', question_limit=8, experience='3', target_level='senior',
                                    resume=resume, job_description=jd))
            question = quick_question(s, answer)
            rows.append(dict(source=source, answer=answer, expected=expected,
                             observed=question.get('probe'), question=question['content']))
    return rows


def run():
    raw = urllib.request.urlopen
    rows = []
    for mode in ('guided', 'phi3:mini', 'mistral:latest'):
        for source, jd, resume, answer in CASES:
            s = create_session(dict(role='Full-Stack Developer', question_limit=8, experience='3', target_level='senior',
                               model=mode, resume=resume, job_description=jd))
            calls = []
            def observe(*args, **kwargs):
                calls.append('attempted')
                try:
                    return raw(*args, **kwargs)
                except OSError as exc:
                    calls[-1] = type(exc).__name__
                    raise
            with patch('urllib.request.urlopen', side_effect=observe):
                start = time.perf_counter()
                result = (quick_question if mode == 'guided' else voice_question)(s, answer)
                ms = round((time.perf_counter()-start)*1000, 2)
            row = dict(mode=mode, source=source, milliseconds=ms, ollama=calls,
                       method=result.get('generation_method'), fallback=result.get('fallback_reason'),
                       question=result['content'], opening=s['messages'][0]['content'],
                       answer=answer, jd=jd, resume=resume)
            print(mode,source,ms,calls,row['fallback'],row['question'],flush=True)
            rows.append(row)
    return rows

if __name__ == '__main__':
    data = run()
    out = Path('reports')
    out.mkdir(exist_ok=True)
    (out/'full_stack_results.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    (out/'full_stack_controls.json').write_text(json.dumps(follow_up_controls(), indent=2), encoding='utf8')
