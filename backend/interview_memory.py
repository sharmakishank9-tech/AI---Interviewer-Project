"""Derive memory from committed dialogue plus the current answer, never from retries."""
import re

from backend.role_plan import term_pattern, valid_sentences

OWNERSHIP = re.compile(
    r"\b(?:I (?:personally )?|^)(?:led|owned|managed|directed|headed|was responsible for|"
    r"wrote all|implemented|designed|built)\b", re.I)
OBSERVER = re.compile(
    r"\b(?:only (?:observed|watched|shadowed|assisted)|(?:just|merely) (?:watched|observed)|"
    r"(?:was|am) (?:just |only )?an observer|limited to (?:watching|observing)|"
    r"(?:did not|didn't|never) (?:lead|own|manage|build|implement|design))\b", re.I)
NEGATIVE_USE = re.compile(
    r"\b(?:never (?:used|worked with|used to work with|worked on|done|learned|tried)|"
    r"no (?:hands-on |prior |direct )?experience (?:in|with|of)|"
    r"(?:haven't|have not|didn't|did not) (?:used?|work(?:ed)? with))\s+(?:any )?$", re.I)
POSITIVE_USE = re.compile(
    r"\b(?:used|worked (?:with|on)|built|wrote|implemented|developed|managed|led|designed|"
    r"created|proficient in|experienced in|skilled in|expert in|deployed|maintained)\b", re.I)
NON_CLAIM = re.compile(r"\b(?:not|never|no|without|would|could|want to|hope to|didn't|haven't)\b", re.I)
DETAILED = re.compile(r"\b(?:tested|checked|compared|verified|validated|measured|delivered|"
                      r"reduced|increased|saved|confirmed|reconciled|resulted)\b|\d\s*%", re.I)


def denies(text, pattern):
    text = text.replace('’', "'")
    return any(NEGATIVE_USE.search(text[:m.start()]) for m in pattern.finditer(text))


def coverage(session, plan, answer=None):
    """Keep questions, literal mentions and cues of detail separate."""
    questions = [m['content'] for m in session['messages'] if m['role'] == 'assistant' and m.get('category')]
    answers = [m['content'] for m in session['messages'] if m['role'] == 'user']
    if answer is not None:
        answers.append(answer)
    rows = []
    for item in plan:
        pattern = term_pattern(item['term'])
        asked = [i for i, q in enumerate(questions, 1) if pattern.search(q)]
        mentioned = [i for i, a in enumerate(answers, 1) if pattern.search(a)]
        denied = [i for i in mentioned if denies(answers[i-1], pattern)]
        detail = [i for i in mentioned if i not in denied and any(
            pattern.search(line) and DETAILED.search(line) for line in statements(answers[i-1]))]
        rows.append(dict(term=item['term'], asked=asked, mentioned=mentioned, denied=denied, detail=detail))
    return rows


def select_focus(session, plan, answer):
    if not plan:
        return None
    rows = coverage(session, plan, answer)
    available = [i for i, row in enumerate(rows) if not row['denied']]
    if not available:
        return None

    def priority(index):
        row = rows[index]
        pattern = term_pattern(row['term'])
        return (bool(row['detail']), len(row['asked']),
                not pattern.search(answer), not pattern.search(session['resume']),
                max(row['asked'], default=0))
    return plan[min(available, key=priority)]


def statements(text):
    return [sentence.strip() for _, sentence in valid_sentences(text) if sentence.strip()]


def same_work(earlier, current):
    def keywords(line):
        return set(re.findall(r'\b[a-z]{4,}\b', line.lower())) - {
            'that', 'this', 'with', 'team', 'work', 'only', 'from', 'project', 'have', 'role'}
    if re.search(r'\b(?:different|another|unrelated)\b', current, re.I):
        return False
    return bool(keywords(earlier) & keywords(current) or
                re.search(r'\b(?:that (?:work|project)|this (?:work|project)|my job was limited|'
                          r'I was an observer|I only observed[.!]?$)\b', current, re.I))


def conflicts(session, plan, answer=None):
    """Return possible discrepancies with both original quotes for human review."""
    history = [('RESUME', statements(session.get('resume', '')))]
    answers = [m['content'] for m in session['messages'] if m['role'] == 'user']
    if answer is not None:
        answers.append(answer)
    found = {}
    for number, text in enumerate(answers, 1):
        lines = statements(text)
        for line in lines:
            for item in plan if NON_CLAIM.search(line.replace('’', "'")) else ():
                term = item['term']
                pattern = term_pattern(term)
                if not denies(line, pattern):
                    continue
                for source, claims in reversed(history):
                    claim = next((c for c in claims if pattern.search(c) and POSITIVE_USE.search(c)
                                  and not NON_CLAIM.search(c)), None)
                    if claim:
                        key = 'experience:' + term.casefold()
                        found.setdefault(key, dict(key=key, term=term, source=source, quote=claim,
                                                   answer_number=number, answer_quote=line))
                        break
            if not OBSERVER.search(line):
                continue
            for source, claims in reversed(history):
                claim = next((c for c in claims if OWNERSHIP.search(c) and not NON_CLAIM.search(c)
                              and same_work(c, line)), None)
                if claim:
                    found.setdefault('ownership', dict(key='ownership', term=None, source=source,
                                                       quote=claim, answer_number=number, answer_quote=line))
                    break
        history.append((f'Q{number}', lines))
    questions = [m for m in session['messages'] if m.get('category') and m['role'] == 'assistant']
    for flag in found.values():
        asked = next((i for i, q in enumerate(questions, 1) if q.get('clarifies') == flag['key']), None)
        flag['asked'] = asked
        flag['response'] = answers[asked-1] if asked and asked <= len(answers) else None
    return list(found.values())
