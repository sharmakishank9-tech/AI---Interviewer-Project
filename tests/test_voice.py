import json
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.request
import urllib.error
import wave
from http.server import ThreadingHTTPServer
from backend.voice_runtime import VoiceRuntime, transcript_result, decode_recording, MAX_AUDIO_BYTES
from backend.live_interviewer import Store, handler_class


class VoiceTests(unittest.TestCase):
    def test_unclear_audio_does_not_become_an_answer(self):
        segment = lambda text, log=-0.2, silence=0.01: SimpleNamespace(text=text, avg_logprob=log, no_speech_prob=silence)
        self.assertTrue(transcript_result([])['retry'])
        self.assertTrue(transcript_result([segment('maybe', log=-1.8)])['retry'])
        self.assertTrue(transcript_result([segment('noise', silence=0.9)])['retry'])
        self.assertTrue(transcript_result([segment('noise', log=float('nan'))])['retry'])
        self.assertTrue(transcript_result([segment('a'*3001)])['retry'])
        result = transcript_result([segment(' I built APIs. '), segment(' I wrote tests. ')])
        self.assertFalse(result['retry'])
        self.assertEqual(result['text'], 'I built APIs. I wrote tests.')

    def test_request_limits_checked_before_loading_models(self):
        runtime = VoiceRuntime()
        for data in (b'', b'a'*(MAX_AUDIO_BYTES+1)):
            with self.assertRaises(ValueError): runtime.transcribe(data)
        for text in (None, '', 'a'*1501):
            with self.assertRaises(ValueError): runtime.speak(text)

    def test_silence_requests_retry_without_loading_recognition_model(self):
        import numpy as np
        voice = VoiceRuntime()
        with patch.object(voice, 'require_ready'), patch.object(voice,'warm_recognition') as load:
            with patch('backend.voice_runtime.decode_recording', return_value=np.zeros(16000)):
                result = voice.transcribe(b'silent')
            self.assertTrue(result['retry'])
            self.assertEqual(result['text'], '')
            load.assert_not_called()

    def test_preview_skips_busy_recognizer_and_never_truncates_final_audio(self):
        import numpy as np
        voice = VoiceRuntime()
        calls = []
        def recognize(samples, **kwargs):
            calls.append((len(samples), kwargs['beam_size'], kwargs.get('temperature'), kwargs.get('max_new_tokens')))
            return [], None
        voice.stt = SimpleNamespace(transcribe=recognize)
        with patch.object(voice, 'require_ready'), patch('backend.voice_runtime.decode_recording', return_value=np.ones(16000*9)):
            with voice.recognition_lock:
                self.assertTrue(voice.transcribe(b'preview', preview=True)['retry'])
            voice.transcribe(b'preview', preview=True)
            voice.transcribe(b'final')
        with patch.object(voice, 'require_ready'), patch('backend.voice_runtime.decode_recording', return_value=np.ones(24000)):
            voice.transcribe(b'short', preview=True)
        self.assertEqual(calls, [(16000*6, 1, 0.0, 48), (16000*9, 3, None, None), (24000, 1, 0.0, 12)])

    def test_decoder_resamples_and_bounds_duration(self):
        def wav(seconds):
            output = BytesIO()
            with wave.open(output, 'wb') as file:
                file.setnchannels(2); file.setsampwidth(2); file.setframerate(8000)
                file.writeframes(b'\x00'*int(8000*4*seconds))
            return output.getvalue()
        self.assertEqual(len(decode_recording(wav(1))), 16000)
        with self.assertRaises(ValueError): decode_recording(wav(122))

    def test_kokoro_speed_dtype_matches_model(self):
        import numpy as np
        from voice.tts_engine import SpeedTypeSession
        class Session:
            def get_inputs(self): return [SimpleNamespace(name='speed', type='tensor(float)')]
            def run(self, names, inputs): return inputs
        result = SpeedTypeSession(Session()).run(None, {'speed': np.array([1], dtype=np.int32), 'input_ids': [[0,1,0]]})
        self.assertEqual(result['speed'].dtype, np.float32)
        self.assertEqual(result['input_ids'], [[0,1,0]])

    def test_voice_http_and_cross_origin(self):
        class Engine:
            def status(self): return {'ready': True}
            def speak(self, text): return b'RIFF'+text.encode()
            def transcribe(self, data, *, preview=False): return {'text': 'Draft' if preview else 'Test answer', 'retry': False}
        with tempfile.TemporaryDirectory() as directory:
            server = ThreadingHTTPServer(('127.0.0.1', 0), handler_class(Store(Path(directory)/'test.db'), Engine()))
            worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
            base = f'http://127.0.0.1:{server.server_port}'
            def request(path, data=None, headers=None):
                return urllib.request.urlopen(urllib.request.Request(base+path, data=data, headers=headers or {}), timeout=5)
            try:
                with request('/api/voice/status') as response: self.assertTrue(json.load(response)['ready'])
                with request('/api/voice/speak', b'{"text":"Hello"}') as response:
                    self.assertEqual(response.headers['Content-Type'], 'audio/wav')
                    self.assertEqual(response.read(), b'RIFFHello')
                with request('/api/voice/transcribe', b'audio') as response:
                    self.assertEqual(json.load(response)['text'], 'Test answer')
                with request('/api/voice/transcribe', b'audio', {'X-Cadence-Preview':'1'}) as response:
                    self.assertEqual(json.load(response)['text'], 'Draft')
                with self.assertRaises(urllib.error.HTTPError) as error:
                    request('/api/voice/transcribe', b'audio', {'Origin':'https://unrelated.example'})
                self.assertEqual(error.exception.code,403)
                error.exception.close()
                with self.assertRaises(urllib.error.HTTPError) as error: request('/api/voice/transcribe', b'')
                self.assertEqual(error.exception.code,400)
                error.exception.close()
            finally:
                server.shutdown(); server.server_close(); worker.join()
