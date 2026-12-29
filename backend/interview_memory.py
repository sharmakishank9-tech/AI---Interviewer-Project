"""Derive memory from committed dialogue plus the current answer, never from retries."""
import re

from backend import claim_context as context, practice_cases
from backend.role_plan import term_pattern, valid_sentences, clauses

OWNERSHIP = re.compile(
    r"\b(?:I (?:personally )?|^)(?:led|owned|managed|directed|headed|was responsible for|"
    r"wrote all|implemented|designed|built)\b", re.I)
OBSERVER = re.compile(
    r"\b(?:only (?:observed|watched|shadowed|assisted)|(?:just|merely) (?:watched|observed)|"
    r"(?:was|am) (?:just |only )?an observer|limited to (?:watching|observing)|"
    r"(?:did not|didn't|never) (?:lead|own|manage|build|implement|design|led|owned|managed|built|implemented|designed))\b", re.I)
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
    chosen = plan[min(available, key=priority)]
    index = session.get("question_count", 0)
    categories = session.get("question_plan", [])
    if (session.get("experience_plan") and index < len(categories) and categories[index] == "technical"
            and not practice_cases.select(session, chosen)):
        # A duty can be split into a generic object and its tool ("reproduce
        # failures with randomized testing"). Keep both parts of that same duty.
        for start, clause in clauses(session["job_description"]):
            if not (start <= chosen["start"] and chosen["end"] <= start + len(clause)):
                continue
            for i in available:
                alternative = plan[i]
                if (alternative is not chosen and start <= alternative["start"]
                        and alternative["end"] <= start + len(clause)
                        and practice_cases.select(session, alternative)):
                    return alternative
            break
    return chosen


def statements(text):
    return [sentence.strip() for _, sentence in valid_sentences(text) if sentence.strip()]


def conflicts(session, plan, answer=None):
    """Return possible discrepancies with both original quotes for human review."""
    history = [('RESUME', statements(session.get('resume', '')))]
    answers = [m['content'] for m in session['messages'] if m['role'] == 'user']
    if answer is not None:
        answers.append(answer)
    found, measurements, last_skill = {}, {}, {}
    flagged_scopes = set()
    adaptive = bool(session.get("experience_plan"))
    # Multiword JD requirements may hide a technology inside a longer
    # phrase. Use only known names when clarifying a direct denial.
    terms = [item["term"] for item in plan]
    if adaptive:
        from backend.grounding import TOPICS
        known = {term.casefold() for term in terms}
        jd = session["job_description"].lower()
        terms.extend(t for t in (*TOPICS, "Vue", "Spring Boot", "Go", "Angular", "Redis", "Kotlin", "Rust")
                     if t.casefold() not in known and t.lower() in jd and term_pattern(t).search(jd))
    patterns = [(term, term_pattern(term)) for term in terms]
    for number, text in enumerate(answers, 1):
        lines = statements(text)
        for index, line in enumerate(lines):
            standalone = adaptive and index and context.CORRECTION.fullmatch(lines[index-1])
            correction = adaptive and bool(context.CORRECTION.match(line) or standalone)
            quote = lines[index-1] + " " + line if standalone else line
            metric = context.measurement(line) if adaptive else None
            if metric:
                scope, value, name = metric
                prior = measurements.get(scope)
                if prior and number != prior[0] and prior[1] != value and scope not in flagged_scopes:
                    key = f"metric:{name}:{prior[0]}:{prior[3]}"
                    flagged_scopes.add(scope)
                    found[key] = dict(key=key, term=None, metric=name, source=f"Q{prior[0]}",
                                      quote=prior[2], answer_number=number, answer_quote=quote,
                                      corrected=correction)
                measurements[scope] = (number, value, line, index)
            for term, pattern in patterns:
                hit = pattern.search(line)
                if not hit or (term == "Go" and "Go" not in line):
                    continue
                denial = denies(line, pattern)
                key = 'experience:' + term.casefold()
                if adaptive and (context.HYPOTHETICAL.search(line) or context.TIME_CHANGE.search(line)
                                 or context.OTHER.search(line[:hit.end()]) or "?" in line):
                    continue
                if not denial:
                    if (adaptive and context.personal_use(line, pattern, POSITIVE_USE)
                            and not NON_CLAIM.search(line.replace('’', "'"))):
                        prior = last_skill.get(key)
                        if prior and prior[0] != number and prior[2]:
                            found.setdefault(key, dict(key=key, term=term, source=f"Q{prior[0]}",
                                             quote=prior[1], answer_number=number, answer_quote=quote,
                                             reverse=True, corrected=correction))
                        last_skill[key] = (number, line, False)
                    continue
                if adaptive and re.search(r"\b(?:never|no (?:hands-on )?experience|haven't|have not)\b", line, re.I):
                    if not context.different_scope("", line, pattern):
                        last_skill[key] = (number, line, True)
                for source, claims in reversed(history):
                    claim = next((c for c in claims if pattern.search(c) and (term != "Go" or "Go" in c) and POSITIVE_USE.search(c)
                                  and (not adaptive or (
                                      ((source == "RESUME" and not context.OTHER.search(c))
                                       or context.personal_use(c, pattern, POSITIVE_USE))
                                      and not context.different_scope(c, line, pattern)))
                                  and not NON_CLAIM.search(c)), None)
                    if claim:
                        found.setdefault(key, dict(key=key, term=term, source=source, quote=claim,
                                                   answer_number=number, answer_quote=quote, corrected=correction))
                        break
            if not OBSERVER.search(line) or context.HYPOTHETICAL.search(line):
                continue
            for source, claims in reversed(history):
                claim = next((c for c in claims if OWNERSHIP.search(c) and not NON_CLAIM.search(c)
                              and context.same_work(c, line)), None)
                if claim:
                    found.setdefault('ownership', dict(key='ownership', term=None, source=source,
                                                       quote=claim, answer_number=number, answer_quote=quote,
                                                       corrected=correction))
                    break
        history.append((f'Q{number}', lines))
    questions = [m for m in session['messages'] if m.get('category') and m['role'] == 'assistant']
    for flag in found.values():
        asked = next((i for i, q in enumerate(questions, 1) if q.get('clarifies') == flag['key']), None)
        flag['asked'] = asked
        flag['response'] = answers[asked-1] if asked and asked <= len(answers) else None
        flag['status'] = ('answered' if flag['response'] else 'asked' if asked else
                          'corrected' if flag.get('corrected') else 'review')
    return list(found.values())
