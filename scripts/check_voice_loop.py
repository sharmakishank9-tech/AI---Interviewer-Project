"""Real local STT -> interview -> TTS smoke test using synthetic spoken audio.

Does not test a human microphone, speakers, browser playback or Teams.
"""
from uuid import uuid4
import json
from io import BytesIO
from pathlib import Path
import time
import urllib.request
import wave

BASE = "http://127.0.0.1:8001"


def post(path, data, content_type="application/json"):
    request = urllib.request.Request(BASE+path, data=data, headers={"Content-Type":content_type})
    with urllib.request.urlopen(request, timeout=240) as response:
        return response.read()


def speak(text):
    return post('/api/voice/speak', json.dumps({'text':text}).encode())


if __name__ == '__main__':
    session = json.loads(post('/api/sessions', json.dumps(dict(
        role='Python developer - synthetic voice check', experience='2', target_level='junior', skills='Python, APIs, testing',
        resume='Built inventory APIs in Python with automated tests.',
        job_description='Build Python APIs, write automated tests, collaborate on production issues.',
        question_limit=8)).encode()))
    output = Path('voice/output'); output.mkdir(parents=True, exist_ok=True)
    first = speak(session['messages'][-1]['content'])
    (output/'demo_question.wav').write_bytes(first)
    answer = 'I built an inventory API in Python. I added automated tests for invalid quantities. The tests caught a negative stock bug before release.'
    recording = speak(answer)
    started = time.monotonic()
    transcript = json.loads(post('/api/voice/transcribe', recording, 'audio/wav'))
    stt_done = time.monotonic()
    assert not transcript['retry'], transcript
    assert 'inventory' in transcript['text'].lower(), transcript
    events = [json.loads(line) for line in post('/api/sessions/'+session['id']+'/answer', json.dumps({'answer':transcript['text'],'request_id':str(uuid4()),'turn_id':session['question_count'],'version':session.get('version',0)}).encode()).splitlines()]
    assert events[-1]['type']=='done', events
    next_session = events[-1]['session']
    question = next_session['messages'][-1]['content']
    model_done = time.monotonic()
    audio = speak(question)
    tts_done = time.monotonic()
    (output/'demo_next_question.wav').write_bytes(audio)
    with wave.open(BytesIO(audio), 'rb') as file: assert file.getnframes()>1000
    silence = BytesIO()
    with wave.open(silence, 'wb') as file:
        file.setnchannels(1); file.setsampwidth(2); file.setframerate(16000); file.writeframes(b'\x00'*64000)
    silent_result = json.loads(post('/api/voice/transcribe', silence.getvalue(), 'audio/wav'))
    assert silent_result['retry'] and not silent_result['text'], silent_result
    result = dict(session_id=session['id'], transcript=transcript, next_question=question,
                  stt_seconds=round(stt_done-started,2), question_seconds=round(model_done-stt_done,2),
                  tts_seconds=round(tts_done-model_done,2), end_to_audio_ready_seconds=round(tts_done-started,2),
                  silence_rejected=True, note='Synthetic speech HTTP smoke test only; human microphone, browser audio and Teams unverified.')
    Path('reports').mkdir(exist_ok=True)
    Path('reports/voice_loop_smoke.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2), flush=True)
