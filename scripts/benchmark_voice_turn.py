"""Local stage timings using synthetic English audio. No candidate database."""
import json
from time import perf_counter

from backend.live_interviewer import create_session, quick_question
from backend.quick_questions import anticipated_question
from backend.voice_runtime import VoiceRuntime

CASES = [
    ("React", "I developed a small customer dashboard in React for my last project."),
    ("Java", "I implemented a booking service in Java and deployed it on Friday."),
    ("Python", "I created a Python script to prepare the monthly report for the team."),
    ("JavaScript", "We implemented the new reporting service together as a team."),
    ("PostgreSQL", "I tested the new query on the original data and the results matched."),
    ("TypeScript", "I built the service but I never tested it."),
]


def timed(fn, *args):
    start = perf_counter()
    value = fn(*args)
    return value, round(perf_counter() - start, 3)


def run():
    voice = VoiceRuntime()
    for topic, answer in CASES:
        session = create_session(dict(role="Full-Stack Developer", resume="I worked with " + topic,
                                      job_description=f"Build {topic} features. Test APIs and monitor releases.",
                                      experience="3", target_level="senior", question_limit=8))
        # Clear only this private benchmark runtime's cache between independent interviews.
        voice.cached_speech.clear()
        voice.cache_bytes = 0
        opening = session["messages"][0]["content"]
        _, opening_s = timed(voice.speak, opening)
        voice.warm_recognition()
        audio = voice.speak(answer)
        prediction = anticipated_question(session)
        _, background = timed(voice.prefetch, prediction)
        result, stt = timed(voice.transcribe, audio)
        if result["retry"]:
            raise RuntimeError("Unclear synthetic audio: " + topic)
        following, route = timed(quick_question, session, result["text"])
        _, tts = timed(voice.speak, following["content"])
        print(json.dumps(dict(topic=topic, opening=opening_s, background=background,
                              transcript=result["text"], probe=following.get("probe"),
                              cache_hit=following["content"] == prediction, stt=stt,
                              routing=route, tts=tts, total=round(stt+route+tts, 3))), flush=True)


if __name__ == "__main__":
    run()
