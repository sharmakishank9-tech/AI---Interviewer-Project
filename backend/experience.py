"""Level-aware practice. Use experience for question scope, never to grade people."""
import re
from backend import technical_review, practice_cases

from backend.interview_memory import OBSERVER, denies
from backend.role_plan import PERSONAL, UNSAFE, clauses, term_pattern

LEVELS = ("entry", "junior", "mid", "senior", "lead")
SCOPE = {
    "entry": "Explain a concrete example or a first check with guidance.",
    "junior": "Implement and test a small change and explain personal contributions.",
    "mid": "Own a feature across components and verify failure handling.",
    "senior": "Evaluate design trade-offs, operational risk and recovery in production.",
    "lead": "Coordinate decisions across teams and define rollout and recovery criteria.",
}


def profile(years, target):
    if (not isinstance(years, str) or not re.fullmatch(r"[0-9]{1,2}(?:\.[0-9]{1,2})?", years.strip())
            or float(years) > 99):
        raise ValueError("Enter relevant experience in years, including 0 for a first role.")
    if target not in LEVELS:
        raise ValueError("Choose a target role level.")
    value = float(years)
    band = sum(value >= cutoff for cutoff in (1, 3, 5, 8))
    return dict(years=value, start=LEVELS[min(band, LEVELS.index(target))], target=target)


def opening_focus(session):
    plan = session["role_plan"]
    # Prefer a requirement shared with the résumé, without asserting proficiency.
    for item in plan:
        pattern = term_pattern(item["term"])
        if pattern.search(session["resume"]) and not denies(session["resume"], pattern):
            return item
    return plan[0] if plan else None


OPENERS = {
    "entry": "Thinking of a course, practice task or project involving {}, what was the first step you tried?",
    "junior": "What small change involving {} did you make yourself, and how did you check it?",
    "mid": "Walk me through a feature or task involving {}. What decision did you own and how did you verify the result?",
    "senior": "For a decision involving {}, which alternatives did you weigh and what evidence shaped your choice?",
    "lead": "How would you align teams on a decision involving {} and tell whether it delivered the intended outcome?",
}


def opening(session, focus):
    level = session["experience_plan"]["start"]
    topic = focus["term"] if focus else "the main responsibility in this role"
    # Avoid presuming an applicant has used an unfamiliar tool.
    pattern = term_pattern(topic)
    if not pattern.search(session["resume"]) or denies(session["resume"], pattern):
        return [
            "How would you start learning about {} using a small example?",
            "What small task would help you practise {} and check your work?",
            "How would you plan and verify a change involving {} from start to finish?",
            "How would you compare two approaches to {} and control the risks of a change?",
            "How would you coordinate a change involving {} across teams and measure its impact?",
        ][LEVELS.index(level)].format(topic)
    return OPENERS[level].format(topic)


# Technical checks apply to the current exchange. Avoid treating every mention
# of "test" as a successful test, or "never tested" as a denial of experience.
CONCURRENT = re.compile(
    r"\b(?:concurr\w*|simultaneous\w*|at (?:the )?same time|at once|race condition|double.book\w*|"
    r"same (?:free )?slot|slot (?:is|was) (?:free|available)|parallel requests|duplicate (?:orders?|bookings?))\b", re.I)
FAILED = re.compile(
    r"\b(?:both (?:bookings |requests |inserts |orders )?(?:succeeded|went through|were accepted)|"
    r"two (?:confirmed )?(?:bookings|orders) (?:were )?(?:created|saved)|still (?:got|saw) duplicates)\b", re.I)
UNTESTED = re.compile(
    r"\b(?:(?:never|not|didn't|haven't|hasn't|wasn't|couldn't|without)\s+(?:yet |actually )?"
    r"(?:test|testing|tested|check|checked|verify|verified|validate|validated|run tests|tried|looked at|reviewed)|"
    r"(?:tests?|testing|verification)\s+(?:(?:is|are|was|were|still)\s+)*(?:pending|incomplete|missing)|"
    r"(?:no|zero) tests?|not sure (?:if|whether) (?:it|that) work\w*)\b", re.I)
DECLINED = re.compile(
    r"\b(?:no (?:hands.on |prior |direct )?experience|never (?:used|worked|done|tried)|"
    r"(?:haven't|have not) (?:used|worked)|(?:don't|do not) have (?:any )?experience|prefer not|no example)\b|"
    r"^(?:i )?(?:don't know|do not know|not sure|no idea|pass|skip)[.! ]*$", re.I)
TEST = re.compile(r"\b(?:checked|tested|verified|validated|measured|confirmed|compared|simulated|replayed|asserted|would (?:test|check|measure|verify))\b", re.I)
OUTCOME = re.compile(
    r"\b(?:returned|rejected|recovered|dropped|remained|stayed|caught|showed|passed|prevented|"
    r"failed(?! \w+)|succeeded|saved|kept|produced|increased|reduced|matched|improved|resulted|detected|"
    r"blocked|declined|resolved|recorded|reported|received|retained|created no)\b|\d\s*%", re.I)
CERTAINTY = re.compile(
    r"\b(?:guarantees?|proves?|automatically|impossible|always|every possible|all possible|"
    r"by definition|rules? out|can never|cannot \w+|must (?:be|match|succeed|display|return)|"
    r"all (?:possible |server |client )?(?:errors|failures|cases)|exactly once)\b", re.I)
QUALIFIED = re.compile(r"\b(?:not|never|no|doesn't|can't|cannot|isn't|won't|couldn't) (?:necessarily )?$", re.I)
ACTION = re.compile(
    r"\b(?:i|we) (?:personally )?(?:would |also )?(?:implement\w*|develop\w*|buil[dt]|create\w*|"
    r"design\w*|add\w*|chang\w*|switch\w*|optimis\w*|optimiz\w*|put|use[ds]?|set|wrote|made|"
    r"led|introduce\w*|propose\w*|handle\w*|cho[os]\w*|decid\w*|fix\w*)\b", re.I)
MEASUREMENT = re.compile(
    r"\b(?:benchmark\w*|profil\w*|[a-z-]*drill|experiment|load test|trial|simulation)\b|"
    r"\d\s*(?:%|ms\b|seconds?\b|minutes?\b|hours?\b)", re.I)
TRADEOFF = re.compile(r"\b(?:rather than|instead of|alternative|trade.off|at the cost of|because|versus|risk|rollback|roll back|monitor\w*|revert\w*)\b", re.I)


def assess(question, answer):
    """Suggest a next move with a reason. Never treat heuristics as proof."""
    text = answer.strip().replace("’", "'")
    context = question["content"] + " " + text
    behavioral = question["category"] == "behavioral"
    # Limited exceptions for static coaching rules only. Never relax the
    # document / model grounding filters or send this normalized text out.
    screened = re.sub(r"\b(?:race(?= conditions?\b)|ignore(?= (?:stale|older|obsolete) (?:results?|responses?)))\b",
                      "", text, flags=re.I)
    if question["category"] in ("technical", "scenario"):
        if re.search(r"\b(?:react|usestate|useeffect)\b", question["content"], re.I):
            screened = re.sub(r"\b(?:button click|click handler|start of the click)\b", "", screened, flags=re.I)
        if re.search(r"\b(?:search|autocomplete)\b", question["content"], re.I):
            screened = re.sub(r"\bignore (?:any )?completion after\b", "", screened, flags=re.I)
            # "Send another search" describes a network operation. Leave any
            # other imperative or sensitive words in place for screening.
            screened = re.sub(r"\bsend (?:a |the |another |each |a new )?(?:search(?: request)?|query)\b",
                              "", screened, flags=re.I)
        if re.search(r"\b(?:checkout|order|payment)\b", question["content"], re.I):
            screened = re.sub(r"\bsend (?:an? )?(?:(?:brand )?new |duplicate )?order\b", "", screened, flags=re.I)
    if re.search(r"\b(?:concurrent\w*|slot|read committed|unconditional (?:save|write)|transaction\w*)\b", text, re.I):
        screened = re.sub(r"\b(?:a|any|possible) race\b", "", screened, flags=re.I)
    if UNSAFE.search(screened) or PERSONAL.search(text):
        return "unassessed", "Review the response in context."
    if not behavioral and CONCURRENT.search(context) and FAILED.search(text):
        return "conflict", "Explain why both operations succeeded and which rule should prevent that."
    if DECLINED.search(text) or OBSERVER.search(text):
        return "limited", "Ask about related work or offer a hypothetical exercise."
    concept = technical_review.inspect(question, text)
    if concept and not UNTESTED.search(text):
        item, signal = concept
        label = {"mechanism": "A relevant mechanism was mentioned. Verify its use.",
                 "check_claim": "Check this claim against the reference.",
                 "missing_mechanism": "The explanation needs a concrete mechanism."}[signal]
        return signal, label + " " + item.rationale
    if not behavioral and CONCURRENT.search(context):
        if (re.search(r"\b(?:free|available|availability|unoccupied|empty|not (?:yet )?reserved|"
                      r"(?:check(?:ed)?|read|select|looked|queried)\b.{0,60}\bbefore (?:writing|inserting|saving))\b", text, re.I)
                and not re.search(r"\b(?:lock\w*|unique|constraint|atomic|conditional|serializable|reject\w*|conflict)\b", text, re.I)):
            return "race", "Explain how simultaneous writes are handled after both clients see availability."
    if UNTESTED.search(text):
        return "untested", "Describe a concrete check and its expected result."
    if not behavioral and any(not QUALIFIED.search(text[:match.start()])
                              for match in CERTAINTY.finditer(text) if not match.group().lower().startswith("cannot guarantee")):
        return "assumption", "Test the claim against a counterexample or explain its limits."
    if re.search(r"\b(?:we|our|the team)\b", text, re.I) and not re.search(r"\b(?:I|my)\b", text, re.I):
        return "ownership", "Identify the candidate's own decision or contribution."
    if (TEST.search(text) and OUTCOME.search(text)) or (
            MEASUREMENT.search(text) and (OUTCOME.search(text) or re.search(r"\b(?:observed|saw|found)\b", text, re.I))):
        return "example", "The answer mentions a check and an outcome. Verify them in context."
    if not behavioral and ACTION.search(text) and not (TEST.search(text) or MEASUREMENT.search(text)):
        if re.search(r"\b(?:improved|faster|better|more reliable|more efficient)[.! ]*$", text, re.I):
            return "measurement", "Explain the baseline, measurement and observed change."
    if ACTION.search(text) and not (OUTCOME.search(text) or TEST.search(text)):
        return ("outcome", "Explain the effect of the action.") if behavioral else (
            "verification", "Explain how the approach was checked.")
    if not text or len(text.split()) <= 5:
        return "detail", "Give a specific example or a first step."
    if TRADEOFF.search(text) and (TEST.search(text) or OUTCOME.search(text)):
        return "example", "The answer mentions reasoning and an observable check or result."
    return "unassessed", "Check the reasoning and outcome with a trainer."


PROBES = {
    "race": "Suppose two requests both see availability before either writes. What prevents both from succeeding?",
    "conflict": "If only one request should succeed, what could explain both succeeding and how would you investigate it?",
    "untested": "What is the first test you would run, and what result would make it fail?",
    "assumption": "What condition could break that assumption, and how would you test it?",
    "detail": "Could you walk me through one concrete step and what you would look for?",
    "verification": "How did you check that your approach worked?",
    "measurement": "What did you compare before and after the change, and how did you measure it?",
    "ownership": "What part of that work did you personally handle?",
    "outcome": "What happened as a result of your actions?",
}


def probe_for(session, answer):
    # Empty input is speculative speech preparation, never an actual answer.
    if not answer.strip():
        return None
    previous = session["messages"][-1]
    category = session["question_plan"][session["question_count"]]
    if previous.get("probe") or previous.get("category") != category or category == "hr":
        return None
    code, _ = assess(previous, answer)
    if code == "mechanism" and previous.get("knowledge"):
        # A technically plausible fix may leave the role-level decision open.
        # Only probe a responsibility actually requested by this question.
        text = previous["content"]
        if previous.get("depth") == "senior" and re.search(r"\b(?:trade[- ]?offs?|risks?|alternatives?)\b", text, re.I):
            if not re.search(r"\b(?:risk\w*|trade[- ]?off\w*|instead|alternative\w*|versus|cost\w*|overhead|"
                             r"slower|latency|expense|but|downside|compromise|sacrifice\w*)\b", answer, re.I):
                return "tradeoff", "What downside of that approach would matter most in production?"
        if previous.get("depth") == "lead" and re.search(r"\b(?:roll[- ]?out|staged|release decision)\b", text, re.I):
            if not re.search(r"\b(?:rollback|roll back|halt|stop|pause|threshold\w*|metric\w*|canary|monitor\w*|"
                             r"error rate\w*|abort|revert|stage\w*)\b", answer, re.I):
                return "rollout", "What signal would make you pause the rollout, and who should make that call?"
    if code in {"check_claim", "missing_mechanism"}:
        item, _ = technical_review.inspect(previous, answer)
        return code, item.probe
    if code not in PROBES:
        return None
    text = PROBES[code]
    if code == "assumption":
        if re.search(r"\b(?:retries|retry|duplicate|replay|delivery|reconnect)\w*\b", answer, re.I):
            text = "Suppose the same operation is delivered twice or out of order. What would your approach actually guarantee?"
        elif re.search(r"\b(?:tests?|tested|checked|verified|passed)\b", answer, re.I):
            text = "Which failure could slip through that check, and how would you reproduce it?"
    if category == "scenario" and code in ("ownership", "outcome", "verification"):
        text = "In that scenario, what would you measure before deciding the intervention worked?"
    return code, text


def assessment_question(session):
    """A short technical follow-up can omit the technology in the original question."""
    history = session["messages"]
    question = history[-1]
    if question.get("probe") in ("missing_mechanism", "check_claim") and len(history) >= 3:
        original = history[-3]
        if original.get("category") == question.get("category"):
            return original
    return question


def depth(session, answer):
    """Advance after concrete evidence, scaffold gaps, reserve a target scenario."""
    plan = session["experience_plan"]
    previous = session["messages"][-1]
    index = session["question_count"]
    category = session["question_plan"][index]
    if category in ("hr", "scenario"):
        return plan["target"]
    level = LEVELS.index(previous.get("depth", plan["start"]))
    if not answer.strip():
        return LEVELS[level]
    code, _ = assess(assessment_question(session), answer)
    if code in ("example", "mechanism"):
        level += 1
    elif code in ("limited", "detail", "untested", "conflict", "race", "assumption", "check_claim", "missing_mechanism"):
        level -= 1
    return LEVELS[max(0, min(level, LEVELS.index(plan["target"])))]

# The same job responsibility is exercised at progressively broader scopes.
QUESTIONS = {
    "technical": (
        "What would a working example of {} look like, and what would you check first?",
        "How would you reproduce and fix a small mistake involving {}?",
        "What could go wrong where {} interacts with another part of the work, and how would you test that boundary?",
        "Which trade-off would you make to keep {} reliable under pressure, and how would you know when to reverse it?",
        "How would you agree on standards for {} across teams without blocking delivery?",
    ),
    "behavioral": (
        "Tell me about a time you asked for help learning something relevant to {}.",
        "What feedback changed how you approached a task related to {}?",
        "Describe a disagreement about priorities on work like {}. What did you personally decide?",
        "How have you persuaded a team to address a risk in work like {} when a deadline was close?",
        "Tell me about aligning teams with conflicting priorities on work similar to {}. How did you measure progress?",
    ),
    "scenario": (
        "Suppose you encounter an unexpected result while working on {}. What would you check before asking for help?",
        "Imagine a user reports a problem with {} that you cannot reproduce. What would you try next?",
        "Suppose a change to {} breaks a related workflow. How would you isolate the cause and verify your fix?",
        "Imagine a change to {} is already affecting customers. How would you choose between reversing it and fixing it in place?",
        "Suppose two teams depend on {} and disagree about a risky change. How would you coordinate a staged rollout and decide when to stop?",
    ),
    "hr": (
        "What support would help you build confidence with {} in your first month?",
        "Which responsibility related to {} would you like to take on independently next?",
        "What ownership would you want for {} in the first three months?",
        "What support would help you balance delivery and mentoring on work involving {}?",
        "How would you define success in your first quarter leading work across teams on {}?",
    ),
}

# Each situation is explicitly hypothetical. Match responsibilities in the JD,
# not technologies mentioned only in a résumé or a candidate's answer.
SCENARIOS = (
    ("transactions", r"\b(?:booking|reservation|appointment|scheduling|seat allocation)\w*\b",
     "two people try to reserve the same slot at once",
     "the service confirms two reservations for the same slot"),
    ("retries", r"\b(?:checkout|orders?|payments?|purchases?)\b",
     "a customer retries checkout after a timeout",
     "a retry creates a second order after a timeout"),
    ("query_growth", r"\b(?:dashboards?|reporting|queries|sql|postgresql)\b",
     "a dashboard takes ten seconds to load",
     "a dashboard slows down for a small set of users after a release"),
    ("effects", r"\b(?:react|vue|angular|frontend|front.end|interfaces?)\b",
     "an older search result replaces the latest one on screen",
     "a slow response overwrites newer results in the browser"),
    ("retries", r"\b(?:apis?|back.end|microservices?|distributed systems?)\b",
     "a client receives a timeout even though the server saved its change",
     "an API sometimes times out after it commits a change"),
)


def planned_question(session, answer, focus, level):
    category = session["question_plan"][session["question_count"]]
    index = LEVELS.index(level)
    topic = focus["term"] if focus else "a core task in this role"
    if category == "technical":
        case = practice_cases.select(session, focus)
        if case:
            return case.question(level), focus
    if category == "technical" and re.search(r"full[ -]?stack|developer|software|web engineer", session["role"], re.I):
        # Prefer an applied question over a generic template when the JD
        # actually calls for this technology. No implied past project.
        challenge = {
            "css": (
                "How would you use CSS to stop a large image overflowing a narrow container?",
                "Which CSS rules would keep a responsive image within its container without distorting it?",
                "How would you prevent image overflow in a shared CSS layout and test it across viewport sizes?",
            ),
            "time zones": (
                "How would you display one timestamp in two different time zones?",
                "How would you store an instant and render it for users in different time zones?",
                "How would you verify that a timestamp represents the same instant across time zones during daylight saving changes?",
            ),
            "randomized testing": (
                "Which details from randomized testing would help you reproduce a failure?",
                "How would you reproduce a failure from randomized testing on a teammate's machine?",
                "What would you capture during randomized testing to replay a failure after a generator upgrade?",
            ),
            "react": (
                "In React, what value would you see if you read state just after calling the setter in a click handler?",
                "How would you prevent a stale search response from replacing newer results in React?",
                "In React, how would you prevent stale search results under load and test out-of-order responses?",
            ),
            "postgresql": (
                "Why might PostgreSQL use a sequential scan on a small table even with an index?",
                "How would you investigate why PostgreSQL picked a sequential scan over an index?",
                "PostgreSQL switches to a sequential scan after a release. What evidence would justify changing the index?",
            ),
            "javascript": (
                "How would you handle an HTTP 404 when using the native JavaScript fetch API?",
                "How would you distinguish a network outage from an HTTP 500 in JavaScript using fetch?",
                "How would you test a JavaScript fetch client that treats HTTP 500 responses as successful?",
            ),
        }.get(topic.lower())
        if challenge:
            return challenge[0 if index < 2 else 1 if index == 2 else 2], focus
    if (category == "scenario" and not any(m.get("category") == category for m in session["messages"])
            and re.search(r"full[ -]?stack|developer|software|web engineer", session["role"], re.I)):
        # Wording can change while the underlying failure stays the same.
        covered = {m.get("assessment", {}).get("reference_key") for m in session["messages"]}
        for concept, pattern, simple, complex_case in SCENARIOS:
            if concept in covered:
                continue
            for start, phrase in clauses(session["job_description"]):
                match = re.search(pattern, phrase, re.I)
                if not match:
                    continue
                # Avoid reintroducing denied tools as required knowledge.
                item = dict(term=match.group(), start=start+match.start(), end=start+match.end())
                prompt = (
                    "What would you expect to see, and how would you reproduce it?",
                    "What would you check on the client and server before changing code?",
                    "What change would you make, and how would you test the failure path?",
                    "How would you protect users immediately and verify a durable fix under concurrent traffic?",
                    "How would you split responsibility across teams and decide whether to pause the rollout?",
                )[index]
                situation = simple if index < 2 else complex_case
                return f"Suppose {situation}. {prompt}", item
    if not focus and session["role_plan"] and category == "technical":
        return "What related skill would help you learn this part of the role?", None
    if category == "behavioral" and assess(session["messages"][-1], answer)[0] == "limited":
        return f"What have you learned from someone else that could help you approach {topic}?", focus
    return QUESTIONS[category][index].format(topic), focus


# These are suggestions to check with a trainer. A cue missing from the
# transcript does not establish that the candidate lacks a skill.
PRACTICE = {
    "entry": ((TEST, "Describe your first check and what you expect to see."),),
    "junior": ((TEST, "Show how you would reproduce the issue and test your change."),),
    "mid": ((re.compile(r"\b(?:fail\w*|error\w*|edge case|timeout|retry|exception|invalid|reject\w*)\b", re.I),
             "Walk through a failure path and the result you would expect."),
            (TEST, "Give one test that verifies the fix across components.")),
    "senior": ((re.compile(r"\b(?:rollback|roll back|revert\w*|disable\w*|pause\w*|mitigat\w*|isolat\w*|stop\w*|recover\w*)\b", re.I),
                "Describe how you would limit user impact and when you would roll back."),
               (TRADEOFF, "Compare two approaches and explain why you would choose one."),
               (TEST, "Give a measurable check that would confirm recovery.")),
    "lead": ((re.compile(r"\b(?:teams?|owners?|coordinate|assign|delegate)\b", re.I),
              "Name who owns each decision across teams."),
             (re.compile(r"\b(?:rollback|roll back|pause|stop|threshold|halt|abort)\b", re.I),
              "Set a measurable condition for pausing or reversing the rollout.")),
}


def growth_review(session, evidence):
    plan = session["experience_plan"]
    rows = []
    for number, row in enumerate(evidence, 1):
        if row["category"] == "hr":
            continue
        question = dict(content=row["question"], category=row["category"])
        saved = row.get("assessment")
        code, note = (saved["signal"], saved["note"]) if saved else assess(question, row["answer"])
        if not saved and number < len(evidence) and evidence[number].get("probe") == "clarification":
            code, note = "clarification", "Check both accounts and the clarification in context."
        rows.append(dict(question_number=number, category=row["category"], depth=row["depth"],
                         quote=row["answer"][:240], signal=code, note=note))
        if saved:
            rows[-1].update(saved)
        if number < len(evidence):
            following = evidence[number]
            action = ("clarify" if following.get("probe") == "clarification" else
                      "follow_up" if following.get("probe") else "next")
            rows[-1].update(next_action=action, next_question=following["question"])
        if not saved and code in {"mechanism", "check_claim", "missing_mechanism"}:
            item, _ = technical_review.inspect(question, row["answer"])
            rows[-1].update(topic=item.topic, reference=item.reference)
    target = next((r for r in rows if r["category"] == "scenario" and not
                   evidence[r["question_number"]-1].get("probe")), None)
    practice = "The target scenario has not been answered yet."
    if target:
        follow = next((r for r in rows if r["question_number"] == target["question_number"]+1
                       and evidence[r["question_number"]-1].get("probe")), None)
        latest = follow or target
        start, end = target["question_number"], latest["question_number"]
        text = " ".join(item["answer"] for item in evidence[start-1:end])
        prompt = latest["note"]
        if latest["signal"] in {"example", "mechanism", "unassessed", "limited", "detail"}:
            prompt = next((cue for pattern, cue in PRACTICE[plan["target"]] if not pattern.search(text)),
                          "Review the proposed approach with a trainer and try a different failure case.")
        practice = f"Q{start}" + (f"–{end}" if start != end else "") + " · " + prompt
    return dict(**plan, responsibility=SCOPE[plan["target"]], practice=practice, turns=rows)
