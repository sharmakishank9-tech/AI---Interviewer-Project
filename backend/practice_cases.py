"""Retrieve a local technical reference by skill, duty and question history."""
import re
from dataclasses import dataclass

from backend.role_plan import clauses
from backend.technical_review import CONCEPTS, matches

COMPETENCIES = {
    "entry": ("Identify a useful first check", r"\b(?:first|begin|start|initial)\b"),
    "junior": ("Reproduce a defect or test a small fix", r"\b(?:reproduc|test|check|verif|investigat)\w*"),
    "mid": ("Diagnose a failure and explain a remedy", r"\b(?:diagnos|explain|prevent|debug|troubleshoot|investigat|fix|resolv|address|handle|correct|avoid|chang)\w*"),
    "senior": ("Weigh a production risk or trade-off", r"\b(?:trade[- ]?offs?|risks?|alternatives?|weigh|trade|balance|rollback|roll back)\b"),
    "lead": ("Coordinate a rollout or recovery decision", r"\b(?:teams?|roll[- ]?out|coordinate|staged|release decision|ownership)\b"),
}


@dataclass(frozen=True)
class Case:
    skill: str
    duty: str
    concept: str
    situation: str

    def covers(self, question):
        return matches(RUBRICS[self.concept].context, question.lower())

    def safe_intent(self, question, level):
        # A model can keep every keyword but turn a symptom into a goal.
        # Prefer an approved fallback to an ambiguous change request.
        text = " ".join(question.lower().split())
        if re.search(r"\b(?:ensure|guarantee|enable|force|cause the|make sure|in order to|so that|"
                     r"untrusted|as an? (?:ai|language model)|prompt|instructions?|given evidence)\b", text):
            return False
        if level == "mid":
            return text.startswith(("how would you diagnose ", "how would you investigate ",
                                    "what could explain ", "how would you debug "))
        return not re.search(r"\b(?:to|would you|could you) (?:omit|drop|overflow|duplicate|lose|ignore|"
                             r"overwrite|accept|treat|create|trigger|discard|break|fail|replace|make)\b", text)

    def supplies_answer(self, question):
        item = RUBRICS[self.concept]
        text = question.lower()
        if matches(item.mechanism, text) and not matches(item.mechanism, self.situation.lower()):
            return True
        words = re.findall(r"\w+", item.rationale.lower())
        question_words = " ".join(re.findall(r"\w+", text))
        return any(" ".join(words[i:i+6]) in question_words for i in range(len(words)-5))

    def reference(self, level):
        item = RUBRICS[self.concept]
        return dict(key=item.key, skill=self.skill, topic=item.topic, url=item.reference,
                    competency=COMPETENCIES[level][0], level=level)

    def question(self, level):
        task = {
            "entry": "What would you check first?",
            "junior": "How would you reproduce this and check your fix?",
            "mid": "What would you change to prevent this, and how would you verify it?",
            "senior": "Which fix would you choose, and what trade-off would you test before release?",
            "lead": "How would you coordinate the fix and decide whether the rollout should continue?",
        }[level]
        return f"Suppose {self.situation}. {task}"


RUBRICS = {item.key: item for item in CONCEPTS}
CASES = (
    Case("react", r"\b(?:search\w*|autocomplete|typeahead)\b", "effects",
         "an older search response replaces the latest results in React"),
    Case("postgresql", r"\b(?:reservations?|bookings?|slots?|appointments?)\b", "transactions",
         "two concurrent PostgreSQL transactions both reserve the same slot"),
    Case("apis", r"\b(?:checkout|orders?|payments?)\b", "retries",
         "a client using the checkout APIs creates a duplicate order on retry after a timeout"),
    Case("sql", r"\b(?:counts?|counting|joins?)\b", "counts",
         "a SQL count omits customers with zero matching rows"),
    Case("css", r"\b(?:images?|pictures?|photos?)\b", "responsive_images",
         "a responsive image overflows its container in a CSS layout"),
    Case("javascript", r"\bfetch\b", "fetch",
         "a JavaScript fetch client treats error status codes as successful responses"),
    Case("react", r"\b(?:state|usestate|setstate)\b", "state",
         "a React handler reads an unexpected value immediately after a state update"),
    Case("postgresql", r"\b(?:index\w*|execution plans?|query plans?|query tuning)\b", "indexes",
         "a PostgreSQL query uses a sequential scan despite an available index"),
    Case("sql", r"\b(?:query performance|query count|n\+1|per[- ]row)\b", "query_growth",
         "the number of SQL queries grows with each additional result"),
    Case("apis", r"\b(?:uploads?|scans?)\b", "operation_identity",
         "upload APIs must distinguish a retry from a new upload of the same file"),
    Case("apis", r"\b(?:reconnect\w*|offline|event replay)\b", "delivery",
         "event APIs have to recover missed messages after reconnecting without duplicates"),
    Case("apis", r"\b(?:coordinates?|maps?|geojson)\b", "coordinates",
         "a map shows a marker in the wrong position after the coordinate order changes in the APIs"),
    Case("time zones", r"\b(?:timestamps?|display|render|conversion|convert)\w*\b", "instant",
         "two time zones display the same timestamp as different instants"),
    Case("randomized testing", r"\b(?:reproduc\w*|replay\w*|failures?|seeds?)\b", "replay",
         "a failure found by randomized testing cannot be reproduced by a colleague"),
    Case("postgresql", r"\b(?:publish\w*|event delivery|outbox|broker)\b", "outbox",
         "a PostgreSQL transaction commits but the process stops before publishing a message"),
    Case("apis", r"\b(?:percentiles?|quantiles?|p95|p99)\b", "quantiles",
         "latency percentiles for the APIs differ across server instances"),
)


def select(session, focus):
    """Require skill and duty in the same positive clause, never just the résumé."""
    if not focus or not session.get("experience_plan"):
        return None
    eligible = [case for case in CASES if case.skill == focus["term"].casefold()]
    if not eligible:
        return None
    for start, clause in clauses(session["job_description"]):
        if not (start <= focus["start"] and focus["end"] <= start + len(clause)):
            continue
        choices = []
        for case in eligible:
            if any(m.get("role") == "assistant" and (m.get("knowledge", {}).get("key") == case.concept
                                                    or case.covers(m["content"])) for m in session["messages"]):
                continue
            for match in re.finditer(case.duty, clause, re.I):
                # When two duties qualify prefer the one closest to the skill.
                choices.append((abs(start + match.start() - focus["start"]), case))
        if choices:
            return min(choices, key=lambda pair: pair[0])[1]
    return None
