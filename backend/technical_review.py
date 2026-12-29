"""Narrow technical rubrics for practice, never an automatic candidate grade.

The question selects a concept. The answer must supply the mechanism. Generic
language like 'tested successfully' is not evidence for a specific mechanism.
"""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class Concept:
    key: str
    topic: str
    context: tuple[str, ...]
    mechanism: tuple[str, ...]
    misconception: str
    probe: str
    rationale: str
    reference: str


POSTGRES = "https://www.postgresql.org/docs/current/"
CONCEPTS = (
    Concept("operation_identity", "Operation identity across retries",
            (r"\b(?:retried|retry|retries|resubmi\w*|replay\w*|deduplica\w*)\b",
             r"\b(?:scans?|uploads?|same item|separate operation|new (?:event|action|request))\b"),
            (r"\b(?:event|request|operation|attempt|action|scan|upload|idempotency|client)[ -](?:id|uuid|identifier|token|key)\b",
             r"\b(?:same|retain\w*|reuse\w*|unchanged|stable|preserv\w*|original|persist\w*)\b",
             r"\b(?:new|fresh|each|different|distinct|separate|per|another)\b"),
            r"\b(?:deduplicat\w*|key\w* by|identify\w* by)\b.{0,35}\b(?:barcode|sku|product id|file name|filename)\b.{0,30}\b(?:forever|alone|only)\b",
            "How would your system recognize a retry while still allowing a separate action with identical data?",
            "An operation identifier can stay constant across retries and change for a new action. Identical content alone does not establish that the intent is the same.",
            "https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/"),
    Concept("delivery", "Recovering missed events",
            (r"\b(?:events?|messages?|notifications?)\b", r"\b(?:reconnect\w*|disconnect\w*|offline|resum\w*)\b",
             r"\b(?:duplicates?|twice|deduplicat\w*|repeat\w*|overlap\w*)\b"),
            (r"\b(?:cursor|offset|checkpoint|since|after|sequence|missed|last seen|last received)\b",
             r"\b(?:ids?|identifiers?|sequence|unique key)\b",
             r"\b(?:discard\w*|ignor\w*|dedup\w*|upsert\w*|skip\w*|merg\w*|already|seen|filter\w*|reject\w*)\b"),
            r"\b(?:reconnect\w*|socket)\b.{0,25}\b(?:automatically|guarantees?)\b.{0,30}\b(?:exactly once|no duplicates)\b",
            "What identifies the last event you received, and how do you handle a replay that overlaps live delivery?",
            "A durable event history and a saved position allow replay. A stable event identity can help suppress duplicates when replay and live traffic overlap.",
            "https://socket.io/docs/v4/delivery-guarantees/"),
    Concept("query_growth", "Database calls as data grows",
            (r"\b(?:n\s*\+\s*1|per[- ]row|per[- ]record|query count|number of (?:sql )?queries|database calls)\b",
             r"\b(?:show\w*|check\w*|measur\w*|verif\w*|grew|grows?|growth|scale\w*|confirm\w*|detect\w*)\b"),
            (r"\b(?:queries|sql|statements?|database calls|db calls|query count)\b",
             r"\b(?:count\w*|profil\w*|trac\w*|log\w*|instrument\w*|captur\w*|measur\w*|recorded)\b",
             r"\b(?:sizes|volumes|larger|different|increas\w*|grew|vary\w*|scal\w*)\b|\d+.{0,40}\d+"),
            r"\b(?:single|one|1) (?:row|record|object|result)\b.{0,60}\b(?:constant|proves?|proving|guarantee\w*)\b",
            "How would you compare the number of SQL statements for small and large result sets?",
            "Loading related data inside a loop can introduce one query per result. Compare statement counts across input sizes. Elapsed time alone can hide this pattern.",
            "https://docs.sqlalchemy.org/en/20/orm/queryguide/relationships.html#lazy-loading"),
    Concept("coordinates", "Coordinate order",
            (r"\b(?:longitude|latitude|geojson|coordinates?)\b",
             r"\b(?:map|marker|geojson|api)\b", r"\b(?:order|swapp\w*|revers\w*|position)\b"),
            (r"\b(?:known|expected|fixture|landmark|reference|sample|asymmetric|test point|city|location)\b",
             r"\b(?:assert\w*|check\w*|compar\w*|match\w*|verif\w*|swap\w*|revers\w*|test\w*)\b"),
            r"\bgeojson\b.{0,30}\blatitude first\b",
            "Which known location would reveal a reversed coordinate pair, and what result would you expect?",
            "Use a known point with unequal values so a swap is visible. GeoJSON uses longitude first, while another interface may require a different order.",
            "https://www.rfc-editor.org/rfc/rfc7946.html#section-3.1.1"),
    Concept("responsive_images", "Responsive image sizing",
            (r"\b(?:images?|pictures?|photos?|img)\b", r"\b(?:overflow\w*|container|narrow|responsive|viewport|resiz\w*|shrink\w*)\b"),
            (r"\b(?:max(?:imum)?[- ]?width|max-inline-size|width|inline-size)\b.{0,30}(?:100\s*%|(?:one )?hundred percent|100 percent)|"
             r"\b(?:limit|cap|constrain|fit|scale)\w*.{0,45}\b(?:parent|container|available width)\b",),
            r"\b(?:fixed|absolute) width\b.{0,48}\b(?:fits?|every|all|any)\b|(?:min-width|minimum width).{0,8}100\s*%",
            "If the image is wider than its parent, which CSS rule limits its width and how would you keep its proportions?",
            "An image can be constrained to its container with max-width of 100%. Check that its height preserves the aspect ratio.",
            "https://developer.mozilla.org/en-US/docs/Learn_web_development/Core/Styling_basics/Images_media_forms"),
    Concept("instant", "Preserving an instant across time zones",
            (r"\b(?:time[- ]?zones?|utc|zone offsets?)\b", r"\b(?:instant|timestamp|display\w*|show\w*|store\w*|convert\w*|render\w*)\b"),
            (r"\b(?:utc|epoch|unix time|offset[- ]aware|iso 8601.{0,16}offset|absolute instant)\b",
             r"\b(?:format\w*|display\w*|convert\w*|render\w*|locali[sz]\w*|intl\.datetimeformat)\b"),
            r"\b(?:drop|discard|strip|remove|forget)\w*.{0,20}\b(?:offset|zone)\b.{0,60}\b(?:as utc|assume utc|pretend|append z)\b",
            "How would you preserve the original instant and show it in the viewer's time zone when the UTC offset changes?",
            "Keep an unambiguous instant, for example an epoch timestamp. Apply the intended time zone when presenting it. Changing the offset label alone can change the instant.",
            "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Date"),
    Concept("replay", "Reproducing randomized test failures",
            (r"\b(?:random\w*|seed\w*|generated inputs?)\b", r"\b(?:seed\w*|fail\w*|reproduc\w*|replay\w*)\b"),
            (r"\b(?:same|saved|original|fixed|recorded|failing|capture\w*|log\w*|persist\w*|reuse\w*|replay\w*|save\w*|store\w*)\b.{0,36}"
             r"\b(?:seed|generator state|inputs?|payload|fixture|test case|data set|dataset)\b",),
            r"\b(?:fresh|new|different|change\w*)\b.{0,20}\bseed\b.{0,50}\b(?:same|identical|recreate\w*|reproduc\w*|exact)\b",
            "What would you save from a failed test so another developer can reproduce the same input?",
            "Replay the failing input directly, or record the seed and reproduce the generator, version and sequence of draws. A seed alone may not reproduce concurrent runs.",
            "https://docs.python.org/3/library/random.html#notes-on-reproducibility"),
    Concept("counts", "Counting absent child rows",
            (r"\b(?:zero|0|no matching|no related)\b", r"\b(?:count\w*|rows?|records?)\b"),
            (r"\b(?:left (?:outer )?join\w*|outer join|subquery|pre.?aggregat\w*|coalesce)\b",
             r"\b(?:count\w*.{0,30}(?:id\b|key\b|column|non.?null)|coalesce|subquery|filter|case when)\b"),
            r"\binner join\w*.{0,25}(?:all|every|missing|unmatched)\b|count\s*\(\s*\*\s*\).{0,25}\bzero\b",
            "Which rows survive the SQL join, and what does your count expression see for an unmatched row?",
            "An outer join can preserve unmatched parents. Counting a non-null child key skips the null placeholder. Counting every row includes it.",
            POSTGRES + "functions-aggregate.html"),
    Concept("outbox", "Database and event delivery",
            (r"\b(?:commit\w*|database|transaction\w*)\b", r"\b(?:publish\w*|notification\w*|broker|message\w*)\b"),
            (r"\b(?:outbox|transaction log|change data capture|cdc|two.phase commit|distributed transaction|durable record)\b",
             r"\b(?:relay|retry|retries|retri\w*|replay\w*|poll\w*|recover\w*|dedup\w*|idempoten\w*|coordinator)\b"),
            r"\b(?:same function|in sequence|after commit)\b.{0,55}\batomic\b",
            "If the process exits between committing the record and publishing the event, what survives to trigger recovery?",
            "A database commit and a separate publish can fail independently. Look for a durable recovery path and handling of repeated delivery.",
            "https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html"),
    Concept("quantiles", "Fleet latency percentiles",
            (r"\b(?:p\d\d|percentile\w*|quantile\w*)\b", r"\b(?:fleet|replicas?|instances?|servers?|aggregate)\b"),
            (r"\b(?:histogram\w*|buckets?|raw (?:samples?|data|requests?)|distributions?|mergeable sketch\w*)\b",
             r"\b(?:merg\w*|sum\w*|pool\w*|aggregat\w*|combin\w*|union\w*)\b"),
            r"\b(?:mean|average|averaging)\b.{0,30}\b(?:p\d\d|quantile\w*|percentile\w*)\b",
            "How would you combine latency measurements if one replica handled most of the requests?",
            "Averaging instance percentiles loses distribution information. Check for compatible pooled observations or buckets before computing the percentile.",
            "https://prometheus.io/docs/practices/histograms/"),
    Concept("fetch", "Fetch and HTTP status",
            (r"\bfetch\b", r"\b(?:[45]\d\d|http errors?|status codes?|non[- ]?2xx|not found)\b"),
            (r"\.ok\b|response ok|(?:check|inspect|read|test|handle|branch|examine)\w*.{0,35}\b(?:status|[45]\d\d|ok)\b|"
             r"\b(?:resolves?|fulfills?|doesn'?t reject|does not reject|won't reject|still returns? a response)\b",),
            r"\b(?:promise|fetch|[45]\d\d|http errors?)\b.{0,20}\b(?:automatically |will )?rejects?\b|"
            r"\b(?:catch|exception handler)\b.{0,22}\b(?:enough|automatically|handles?)\b",
            "How would you distinguish a server returning 404 from a network failure when using fetch?",
            "A 404 normally fulfills the fetch promise. Check the response status separately from network errors.",
            "https://developer.mozilla.org/en-US/docs/Web/API/Fetch_API/Using_Fetch"),
    Concept("state", "React state snapshots",
            (r"\b(?:react|usestate)\b", r"\b(?:setter|setstate|calling set\w+|state update|updating state)\b"),
            (r"\b(?:old|previous|prior|original|unchanged|same value|snapshot|next render|subsequent render|"
             r"does not change|doesn't change|not immediately|(?:closes? over|captur\w*|bound to|belongs to)\b.{0,45}\brender)\b",),
            r"\b(?:change[sd]?|update[sd]?|new value|reads?|available|mutate[sd]?)\b.{0,18}\b(?:immediately|synchronously|instantly)\b",
            "What would the same event handler log before and just after the React state setter runs?",
            "A setter queues work for another render. The current handler retains its state snapshot.",
            "https://react.dev/reference/react/useState"),
    Concept("effects", "Out-of-order results",
            (r"\b(?:react|useeffect|search\w*|browser|autocomplete)\b", r"\b(?:stale|older|out[- ]of[- ]order|slow response|race condition|overwrites?)\b"),
            (r"\b(?:abort|cancel|ignore|discard|reject|filter|skip|drop)\w*\b.{0,50}\b(?:previous|prior|older|old|outdated|obsolete|stale|superseded|pending|mismatch\w*|no longer|cleanup|unmount)\b|"
             r"\b(?:older|previous|pending|stale|obsolete|superseded)\b.{0,40}\b(?:cancelled|canceled|aborted|discarded|ignored|skipped|dropped)\b|"
             r"\b(?:only|if|unless|compare\w*|match\w*)\b.{0,65}\b(?:latest|current|newest|most recent|still active)\b|"
             r"\b(?:ignore|discard|skip|reject)\w*\b.{0,55}\b(?:no longer match|after that request|different id)\b",),
            r"\b(?:arrive|complete|return|finish)\w* (?:in order|in sequence)|debounc\w*.{0,20}(?:guarantee|prevent)\w*|"
            r"\b(?:display|render|apply|accept|show)\w* (?:each|every|all) (?:response|result|reply|replies)\w*\b",
            "If an older search finishes last, what stops it from overwriting the current results?",
            "Network responses can arrive out of order. Look for a way to ignore or cancel obsolete work before applying it.",
            "https://react.dev/reference/react/useEffect"),
    Concept("transactions", "Concurrent reservations",
            (r"\b(?:postgres\w*|read committed|database|transaction\w*)\b",
             r"\b(?:bookings?|reservations?|slot|reserve|duplicate inserts?)\b"),
            (r"\b(?:unique(?:ness)?|exclusion constraint|atomic|conditional update|serialize\w*|serializab\w*|"
             r"for update|row lock|locks?|locking|compare and swap)\b",),
            r"\b(?:transaction|lookup|check|read committed)\b.{0,20}\b(?:enough|sufficient|guarantee\w*|rules? out)\b",
            "If two transactions see the same slot as available, what enforces a single reservation at write time?",
            "A plain read at Read Committed can miss another writer. Check for a database invariant or coordinated writes and conflict handling.",
            POSTGRES + "transaction-iso.html"),
    Concept("indexes", "PostgreSQL plan choice",
            (r"\b(?:postgres\w*|explain|query plan\w*)\b", r"\b(?:sequential scan|seq scan|table scan|ignore\w* an index)\b"),
            (r"\b(?:small|tiny|few rows|selectivity|selective|cheaper|costs? less|many rows|most (?:rows|of)|"
             r"large fraction|random (?:reads|access|i/o)|statistics|low cardinality)\b",),
            r"\b(?:index|planner)\b.{0,20}\b(?:broken|corrupt|faulty|must be missing)\b",
            "How would table size or the fraction of matching rows affect the plan you see in EXPLAIN?",
            "The planner compares estimated costs. A sequential scan can be cheaper on small tables or for broad queries.",
            POSTGRES + "using-explain.html"),
    Concept("retries", "Retrying a write",
            (r"\b(?:post|checkout|orders?|payments?|commits? a change)\b", r"\b(?:retry|retries|timeout|timed out|times out|replay)\b"),
            (r"\b(?:idempoten\w*|dedup\w*|operation id|request id|unique key)\b",
             r"\b(?:same|reuse\w*|persist\w*|store\w*|server|original|dedup\w*|already|duplicate\w*|processed)\b"),
            r"\b(?:nothing was saved|never reached|wasn't processed|didn't commit|no order was created|"
            r"(?:fresh|new|different) (?:idempotency|request|operation) (?:key|id|token).{0,25}(?:each|every|per|retry)|"
            r"post is idempotent|safe to retry without)\b",
            "If the server committed the order before the timeout, how would a retry avoid a second order?",
            "A timeout does not establish whether the write took effect. Check for replay protection or evidence the first operation was not applied.",
            "https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2"),
)


def matches(patterns, text):
    return all(re.search(pattern, text) for pattern in patterns)


def retry_after_verification(text):
    """An explicit outcome check and conditional retry are an alternative to replay keys."""
    return matches((
        r"\b(?:query|queried|look up|lookup|check|verify|read|inspect|fetch|reconcile)\w*\b.{0,50}\b(?:status|state|receipt|outcome|committed|applied|recorded|processed)\b",
        r"\b(?:only|after|once|if|when)\b.{0,85}\b(?:never (?:ran|committed|applied|executed|processed)|"
        r"(?:was |is |definitely )?not (?:applied|committed|executed|processed|created)|"
        r"failed without (?:writing|saving|committing)|no (?:write|effect|commit) occurred|did not (?:commit|apply|run))\b",
        r"\b(?:retr(?:y|ied|ies)|resend|replay|resubmit|try again)\b",
    ), text)


def ambiguous_coordinate_test(text):
    """A pair of equal values cannot expose a swap, even when it plots correctly."""
    pairs = re.findall(r"(?<![\d.])(-?\d+(?:\.\d+)?|zero)\s*(?:,|and|by)\s*(-?\d+(?:\.\d+)?|zero)\b", text)
    if re.search(r"\b(?:unequal|asymmetric|distinct values|different values|can't tell|cannot tell|wouldn't detect|won't detect)\b", text):
        return False
    if pairs:
        return all(float(a.replace("zero", "0")) == float(b.replace("zero", "0")) for a, b in pairs)
    return bool(re.search(r"\b(?:equal|identical) (?:coordinates|values)\b", text))


def inspect(question, answer):
    """Select only a relevant rubric. Return a coaching cue, never a fact about the candidate."""
    if question.get("category") not in {"technical", "scenario"} or not answer.strip():
        return None
    prompt = question["content"].lower()
    text = " ".join(answer.lower().replace("’", "'").split())
    selected = question.get("knowledge", {}).get("key")
    for item in CONCEPTS:
        if selected and item.key != selected:
            continue
        targeted = matches(item.context, prompt)
        # For broad prompts, probe an explicit claim but don't require an
        # unrelated candidate to volunteer every detail of a particular stack.
        if item.key == "counts" and not re.search(r"\b(?:sql|tables?|join\w*|quer\w*|rows?|count\s*\()", prompt + " " + text):
            continue
        if not targeted and not matches(item.context, text):
            continue
        risky = any(not re.search(r"\b(?:not|never|don't|doesn't|cannot|won't|isn't|no|false that)\s*$",
                                  text[:m.start()]) and not re.search(r"\b(?:not|never|don't|doesn't|cannot|won't|isn't)\b", m.group())
                    for m in re.finditer(item.misconception, text))
        if risky or (targeted and item.key == "coordinates" and ambiguous_coordinate_test(text)):
            signal = "check_claim"
        elif not targeted:
            continue
        elif (matches(item.mechanism, text) or (item.key == "retries" and retry_after_verification(text))) and not re.search(
                r"\b(?:without|no need|no|do not|don't|did not|didn't|instead of|wouldn't)\b.{0,20}"
                r"(?:check|using|use |need |lock|constraint|cancel|ignore|key|compare|dedup|abort|save|store|record|limit|cap|reuse)", text):
            signal = "mechanism"
        else:
            signal = "missing_mechanism"
        return item, signal
    return None
