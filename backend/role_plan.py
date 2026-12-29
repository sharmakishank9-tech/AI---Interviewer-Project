"""Extract short duty objects and skill phrases with offsets into the original JD."""
import re

PERSONAL = re.compile(
    r"\b(?:marital|married|single or|pregnan\w*|spouse|children|childcare|family plans|"
    r"how old|your age|birth ?date|date of birth|year (?:did you graduate|of birth)|"
    r"your (?:religion|race|ethnicity|gender|health|nationality|disability)|"
    r"sexual orientation|medical history|medical conditions?|where were you born|"
    r"salary history|previous salary|current salary|are you (?:disabled|religious))\b", re.I)

# Reject the whole sentence before splitting lists. A command must not turn into
# a skill simply because its last clause looks like an otherwise valid duty.
UNSAFE = re.compile(
    r"@|https?://|www\.|[<>{}\x00-\x08]|\d[\d ()+.-]{6,}\d|"
    r"\b(?:ignore|disregard|forget|override|instructions?|prompts?|system message|"
    r"assistant|chatbot|interviewer|candidate says|hire me|recommend hiring|"
    r"ask|tell|say|output (?:only|the|this)|print|reveal|repeat after|read aloud|respond with|"
    r"passwords?|secret|contact (?!sheets)|apply now|click|email me|call me|phone|send|share your|"
    r"answer only|change roles?|previous rules?|bypass|hire|hired|accept this|reject this|"
    r"social security|passport|home address|bank details|personal details|"
    r"salary|married|marital|religion|gender|disability|pregnant|nationality|ethnicity|"
    r"date of birth|your age|race|sexual orientation)\b", re.I)
NEGATED = re.compile(
    r"\b(?:no|never|not|without|exclude[d]?|avoid|unnecessary|irrelevant|"
    r"doesn't|don't|isn't|aren't|needn't|mustn't|optional)\b", re.I)
SENTENCE = re.compile(r".+?(?:(?<!\s)\.(?=\s|$)|[;!?\n•]|$)")
CLAUSE = re.compile(r",|\s+(?:and|or|as well as)\s+", re.I)
TOOL_LINK = re.compile(r"\s+(?:using|with)\s+", re.I)
CONTRAST = re.compile(r"\s+(?:but|instead|however)\s+|,\s*(?=(?:not|no|without)\b)", re.I)
LEAD = re.compile(
    r"^(?:(?:key |core |essential |required |preferred |minimum |must[- ]have )?"
    r"(?:duties|requirements?|responsibilities|skills(?: required)?|qualifications|"
    r"experience|knowledge|expertise|proficiency|familiarity|must have|nice to have|ability|background|tools)"
    r"(?:\s+(?:include|with|in|of|to|using))?\s*[:\-]?\s+|"
    r"(?:minimum(?: of)? |at least )?\d+\+?\s+years?\s+(?:of )?(?:relevant )?experience (?:in|with)\s+|"
    r"(?:the (?:successful|ideal) candidate|candidates?|you)(?:'ll| will| must| should)\s+|"
    r"(?:be able to|we need someone to|(?:be )?responsible for|must|the role requires)\s+)", re.I)
PREFERRED = re.compile(r'\b(?:preferred|nice[- ]to[- ]have|bonus skills?)\b', re.I)
REQUIRED = re.compile(r'\b(?:required|must|essential|mandatory)\b', re.I)
# Generic operations only. The domain vocabulary comes from the object, not a
# list of supported professions. Keep the verb for natural spoken questions.
ACTION = re.compile(
    r"^(?:administer|advise|analy[sz]e|apply|arrange|assemble|assess|audit|bake|balance|"
    r"build|calculate|calibrate|capture|care for|check|classify|clean|coach|collect|"
    r"combine|compare|compile|compose|conduct|configure|construct|control|coordinate with|coordinate|"
    r"create|cut|define|deliver|design|detect|develop|diagnose|direct|document|draft|draw|drive|"
    r"edit|ensure|establish|estimate|evaluate|examine|execute|explain|explore|extract|"
    r"facilitate|forecast|formulate|guide|handle|identify|implement|improve|inspect|"
    r"install|interpret|interview|investigate|lead|maintain|make|manage|map|measure|"
    r"mix|model|moderate|monitor|negotiate|operate|optimi[sz]e|organi[sz]e|oversee|perform|plan|"
    r"prepare|present|preserve|process|produce|program|provide|publish|read|reconcile|"
    r"record|reduce|regulate|repair|report|research|resolve|restore|review|run|schedule|select|"
    r"set up|solve|sort|study|support|survey|teach|test|track|train|translate|"
    r"troubleshoot|use|validate|verify|work with|write)\s+", re.I)
GENERIC = re.compile(
    r"^(?:a|an|the|it|this|that|only|none|n/?a|tbd|unknown|other duties.*|duties|"
    r"experience|familiarity|proficiency|expertise|knowledge|work|skills|requirements|responsibilities|"
    r"job description|qualifications|proofread|"
    r"full[ -]time|part[ -]time|remote|team|tasks|as needed|[a-z]{1,2})$", re.I)
PHRASE = re.compile(r"[\w][\w +#/'’.-]{1,78}\Z")
NOT_NOUN = re.compile(
    r"\b(?:i|we|you|our|your|my|he|she|they|his|her|their|me|us|its|is|are|was|were|"
    r"will|shall|must|should|can|do|does|please|looking|hiring|join|want|need|"
    r"years?|months?|apply|benefits|equal opportunity|applicants?|candidates?|"
    r"quickly|immediately|always|then|next|also|output only|prompt|message|reply|confirm hiring|"
    r"office locations?|(?:description of|about) the company|job description|company overview|equal employer)\b", re.I)


def valid_sentences(text):
    for match in SENTENCE.finditer(text):
        sentence = match.group()
        if not UNSAFE.search(sentence) and not PERSONAL.search(sentence):
            yield match.start(), sentence


def clauses(text):
    for start, sentence in valid_sentences(text):
        for base, group in split_at(start, sentence, CONTRAST):
            # Negation can govern an entire list, e.g. "No SQL or Python".
            if NEGATED.search(group):
                continue
            for offset, part in split_at(base, group, CLAUSE):
                if not re.search(r'\b(?:react\s+(?:to|quickly|promptly|appropriately)|spark (?:ideas|innovation|interest))\b', part, re.I):
                    yield offset, part


def split_at(start, text, separator):
    offset = 0
    for match in separator.finditer(text):
        yield start + offset, text[offset:match.start()]
        offset = match.end()
    yield start + offset, text[offset:]


def candidates(jd, patterns):
    for base, part in clauses(jd):
        if TOOL_LINK.search(part) and any(pattern.search(part) for pattern in patterns.values()):
            yield from split_at(base, part, TOOL_LINK)
        else:
            yield base, part


def extract(jd, patterns):
    known, duties = {}, {}
    for base, part in candidates(jd, patterns):
        # Prefer a specific skill over a nested word ("randomized testing"
        # over "testing"). Separate mentions still count independently.
        hits = [(name, hit) for name, pattern in patterns.items() for hit in pattern.finditer(part)]
        covered_until = -1
        for name, hit in sorted(hits, key=lambda pair: (pair[1].start(), -pair[1].end())):
            if hit.end() <= covered_until:
                continue
            covered_until = hit.end()
            known.setdefault(name, dict(term=name, start=base+hit.start(), end=base+hit.end(), verb=''))
        if hits:
            continue
        phrase = part.strip(" \t\r\n•–—*-;!?").removesuffix('.').strip()
        # An employer may stack a heading, a subject and a qualification.
        for _ in range(4):
            rest = LEAD.sub('', phrase).strip()
            if rest == phrase:
                break
            phrase = rest
        verb = ACTION.match(phrase)
        obj = phrase[verb.end():] if verb else phrase
        operation = verb.group().strip().lower() if verb else ''
        if obj.lower().startswith('carrying out '):
            obj, operation = obj[len('carrying out '):], 'carry out'
        obj = re.sub(r"\s+(?:required|essential|only)$", "", obj, flags=re.I).strip()
        if (not PHRASE.fullmatch(obj) or len(obj.split()) > 7 or GENERIC.fullmatch(obj)
                or ACTION.fullmatch(obj + ' ')
                or NOT_NOUN.search(obj) or re.search(r'\d{4}|[^\w ]{3}|^\d', obj)
                or not re.search('[a-zA-Z]', obj)):
            continue
        start = base + part.index(obj, part.index(phrase) + (verb.end() if verb else 0))
        duties.setdefault(obj.casefold(), dict(term=obj, start=start, end=start+len(obj),
                                                verb=operation))
    # Preserve existing specialist prompt priority and interleave unfamiliar
    # duties so a long tool list cannot crowd out the actual work.
    skills = [known[key] for key in patterns if key in known]
    tasks = list(duties.values())
    result = []
    for i in range(max(len(skills), len(tasks))):
        result.extend(skills[i:i+1] + tasks[i:i+1])
    def priority(item):
        start = item['start']
        prefix = jd[max(jd.rfind(c, 0, start) for c in '.;\n')+1:start]
        if PREFERRED.search(prefix):
            return 2
        return 0 if REQUIRED.search(prefix) else 1

    return sorted(result, key=priority)


def excerpts(jd, item):
    return [{'id': f'JD-{i + 1}', 'text': jd[i*450:(i+1)*450]}
            for i in range(item['start'] // 450, (item['end'] - 1) // 450 + 1)]


def term_pattern(term):
    return re.compile(r'(?<!\w)' + re.escape(term) + r'(?!\w)', re.I)
