"""Conservative links between explicit statements in a single interview."""
from decimal import Decimal
import re

CORRECTION = re.compile(
    r"^(?:correction|to correct (?:my |the )?(?:earlier |previous )?(?:answer|statement)|"
    r"i (?:need to correct (?:that|my earlier answer)|misspoke|meant to say)|let me correct that)\b[,:.! ]*", re.I)
HYPOTHETICAL = re.compile(
    r"\b(?:if|would|should|could|might|suppose|imagine|hypothetical\w*|aim\w*|target\w*|goal|"
    r"expect\w*|predict\w*|plan to|trying to|for example|perhaps|maybe|probably)\b", re.I)
OTHER = re.compile(
    r"\b(?:my|our|the|a|another) (?:colleague|mentor|manager|team(?:mate)?|coworker|co-worker|"
    r"engineer|developer|partner|lead|supervisor|architect)\b|\b(?:he|she|they|we)\b", re.I)
TIME_CHANGE = re.compile(
    r"\b(?:until|before (?:i|we|joining|starting|that)|since then|later learned|later learnt|"
    r"subsequently|different|another|unrelated|separate|at first|initially|back then|previously)\b", re.I)
SCOPED = re.compile(r"\b(?:on|at|during|for|in|before|after|until|since|outside|except)\b", re.I)
GENERIC = frozenset("""
    that this with team work only from project have role implemented owned designed managed built never
    migration release rollout implementation dashboard service application app system platform project
    development planning job company client observed assisted watched shadowed personally part observer
    worked used using led responsible lead directed about when just during code design manage limited
    and but for did not the was were had help also data own build implement
""".split())
RESPONSIBILITIES = (
    r"lead|led|headed", r"own|owned", r"manage|managed",
    r"build|built|implement|implemented|wrote all", r"design|designed",
)
DENIED_TASKS = re.compile(r"\b(?:did not|didn't|never) (\w+(?: (?:or|and) \w+)*)", re.I)


def words(text):
    return set(re.findall(r"\b[a-z0-9][a-z0-9_-]{2,}\b", text.lower())) - GENERIC


def same_work(earlier, current):
    """Require shared detail or a reference back to the previous work."""
    if TIME_CHANGE.search(current) or HYPOTHETICAL.search(earlier) or OTHER.search(current):
        return False
    # Someone who led a migration may genuinely not have designed it.
    denied = DENIED_TASKS.search(current)
    if denied and not any(re.search(rf"\b(?:{verbs})\b", denied[1], re.I) and
                          re.search(rf"\b(?:{verbs})\b", earlier, re.I) for verbs in RESPONSIBILITIES):
        return False
    return bool(words(earlier) & words(current) or re.search(
        r"\b(?:(?:this|that|same) (?:work|project|migration|example|rollout|release)|"
        r"my job was limited|i was an observer|i only observed[.!]?$)", current, re.I))


def personal_use(line, pattern, positive):
    text = CORRECTION.sub("", line).replace("’", "'")
    hit = pattern.search(text)
    if not hit or HYPOTHETICAL.search(text) or OTHER.search(text[:hit.end()]) or "?" in text:
        return False
    return bool(positive.search(text) and
                re.search(r"^(?:i\b|my (?:role|work)\b)|\bi (?:personally )?\w+", text, re.I))


def different_scope(earlier, current, pattern):
    """An absolute 'never' differs from 'I didn't use it on project B'."""
    if TIME_CHANGE.search(current) or HYPOTHETICAL.search(current):
        return True
    hit = pattern.search(current)
    if not hit:
        return True
    if re.search(r"^(?:on|at|during|for|in)\b", CORRECTION.sub("", current), re.I):
        return not bool(words(pattern.sub(" ", earlier)) & words(current[:hit.start()]))
    if not SCOPED.search(current[hit.end():]):
        return False
    if re.search(r"\b(?:that|same) (?:project|work|release)\b", current, re.I):
        return False
    a = words(pattern.sub(" ", earlier))
    b = words(current[hit.end():])
    return not bool(a & b)


METRIC = re.compile(r"\b(?:latency|response time|load time|duration|runtime|throughput|error rate|"
                    r"failure rate|conversion rate|success rate|uptime|costs?|revenue|processing time)\b", re.I)
VALUE = re.compile(r"(?<![\w.+-])(\d{1,8}(?:\.\d{1,6})?)\s*(%|percent\b|milliseconds?\b|ms\b|seconds?\b|secs?\b|s\b)", re.I)
UNCERTAIN = re.compile(r"\b(?:about|around|approximately|roughly|at least|up to|less than|more than|"
                       r"between|nearly|over|under|not|didn't|never|estimate\w*|percentage points?)\b", re.I)


def measurement(line):
    """Return a comparable metric only for a single explicit result with a matching scope."""
    text = CORRECTION.sub("", line).lower().replace("’", "'")
    names, numbers = list(METRIC.finditer(text)), list(VALUE.finditer(text))
    if (len(names) != 1 or len(numbers) != 1 or HYPOTHETICAL.search(text)
            or UNCERTAIN.search(text) or "?" in text or TIME_CHANGE.search(text)
            or re.search(r"[~≈<>]|\d[,–-]\d", text)):
        return None
    number = numbers[0]
    value = Decimal(number[1])
    unit = "percent" if number[2] in ("%", "percent") else "time"
    if unit == "time" and number[2].startswith("s"):
        value *= 1000
    # Keep project, percentile, time window, direction, 'by' vs 'to' and environment.
    rest = text[:number.start()] + " value " + text[number.end():]
    if re.search(r"\b\d+\b", rest) or not re.search(
            r"\b(?:was|is|measured|recorded|cut|reduced|lowered|increased|dropped|fell|grew|rose|improved|decreased|went)\b", rest):
        return None
    rest = re.sub(r"\b(?:cut|reduced|lowered|decreased)\b", "reduced", rest)
    signature = " ".join(re.findall(r"\w+", rest))
    return (signature, unit), value, names[0].group()
