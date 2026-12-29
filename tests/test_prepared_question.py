import json
import threading
import unittest
from io import BytesIO
from unittest.mock import patch

from backend.live_interviewer import create_session, grounded_question, voice_question
from backend.model_questions import PreparedQuestion, prompt


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.session = create_session(dict(role='Full-Stack Developer', resume='I maintained a React dashboard.',
            job_description='Build React dashboards.', experience='3',
            target_level='senior', question_limit=8, model='qwen3:0.6b', question_mode='model'))
        self.answer = 'I compared the dashboard results with the original database records and tested empty responses.'
        self.text = 'How would you test a React dashboard with empty results?'
        self.slot = threading.BoundedSemaphore(1)
        self.prepared = PreparedQuestion(self.slot)

    def ready(self, text=None):
        def generate(session, answer, timeout):
            return dict(content=text or self.text, grounding_note='validated', depth='mid')
        self.prepared.start(self.session, generate)
        self.prepared.job[2].result(timeout=2)

    def test_preparation_is_isolated_and_consumed_once(self):
        self.ready()
        for change in (dict(id='other'), dict(model='phi3:mini'), dict(question_count=2)):
            self.assertIsNone(self.prepared.take(dict(self.session, **change)))
        with patch('urllib.request.urlopen', side_effect=AssertionError('duplicate model call')):
            actual = voice_question(self.session, self.answer, self.prepared)
        self.assertEqual(actual['generation_method'], 'prepared_model')
        self.assertEqual(actual['content'], self.text)
        self.assertIsNone(self.prepared.take(self.session))

    def test_follow_up_overrides_preparation(self):
        self.ready()
        result = voice_question(self.session, 'I built the feature but I never tested it.', self.prepared)
        self.assertEqual(result['probe'], 'untested')

    def test_audio_prefetch_requires_matching_session_and_runs_once(self):
        self.ready()
        spoken = []
        self.prepared.prepare_audio(dict(self.session, id='other'), spoken.append)
        self.assertFalse(spoken)
        self.prepared.prepare_audio(self.session, spoken.append)
        self.prepared.prepare_audio(self.session, spoken.append)
        self.assertEqual(spoken, [self.text])

    def test_cancelled_job_cannot_start_audio_when_model_finishes(self):
        resume = threading.Event()
        spoken = []
        def generate(session, answer, timeout):
            resume.wait(2)
            return dict(content=self.text, grounding_note='validated', depth='mid')
        self.prepared.start(self.session, generate)
        job = self.prepared.job[2]
        self.prepared.prepare_audio(self.session, spoken.append)
        self.prepared.discard(self.session['id'])
        resume.set()
        job.result(timeout=2)
        self.assertFalse(spoken)

    def test_unsupported_draft_still_requires_validation(self):
        self.ready('How would you run React in Kubernetes?')
        with patch('backend.live_interviewer.grounded_question', side_effect=ValueError('invalid')):
            result = voice_question(self.session, self.answer, self.prepared)
        self.assertEqual(result['generation_method'], 'guided_recovery')
        self.assertNotIn('Kubernetes',result['content'])

    def test_generated_text_uses_server_selected_sources(self):
        response = dict(message=dict(content=json.dumps(dict(question=self.text))))
        with patch('urllib.request.urlopen', return_value=BytesIO(json.dumps(response).encode())):
            result = grounded_question(self.session, self.answer)
        self.assertEqual([s['id'] for s in result['sources']], ['JD-1', 'ANSWER-1'])
        self.assertEqual(result['sources'][1]['text'], self.answer)

    def test_prompt_keeps_unrelated_tools_out_and_preserves_original_citation(self):
        job = 'Build React dashboards. Maintain PostgreSQL backups.'
        self.session['job_description'] = job
        focus = dict(term='React', start=6, end=11)
        messages, sources = prompt(self.session, self.answer, focus, 'technical')
        data = json.loads(messages[-1]['content'])
        self.assertIn('React', data['evidence'][0]['text'])
        self.assertNotIn('PostgreSQL', data['evidence'][0]['text'])
        self.assertEqual(sources[0]['text'], job)
        self.assertEqual(data['evidence'][1]['text'], self.answer)

    def test_changed_focus_uses_fresh_answer_instead_of_playing_draft(self):
        self.ready()
        different = dict(term='Python', start=0, end=6)
        current = dict(term='React', start=6, end=11)
        with patch('backend.live_interviewer.select_focus', side_effect=[current, different]), \
                patch('backend.live_interviewer.grounded_question', return_value={'content': 'Fresh?'}) as generate:
            result = voice_question(self.session, self.answer, self.prepared)
        self.assertEqual(result['content'], 'Fresh?')
        generate.assert_called_once_with(self.session, self.answer, timeout=6)

    def test_discard_on_delete_and_busy_slot(self):
        self.ready()
        self.prepared.discard(self.session['id'])
        with self.slot:
            self.prepared.start(self.session, lambda *_: self.fail('queued a job'))
        self.assertIsNone(self.prepared.take(self.session))
