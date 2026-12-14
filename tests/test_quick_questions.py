import unittest
from backend.live_interviewer import create_session
from backend.quick_questions import quick_question


class GuidedTests(unittest.TestCase):
    def test_model_wait_and_invalid_evidence_use_guided_recovery(self):
        from unittest.mock import patch
        from backend.live_interviewer import voice_question
        session=create_session(dict(role='Analyst',resume='Used SQL',job_description='SQL and forecasting',question_limit=8))
        for error in (TimeoutError(),ValueError('Missing evidence')):
            with patch('backend.live_interviewer.grounded_question',side_effect=error) as model:
                result=voice_question(session,'I checked the totals.')
                self.assertEqual(result['generation_method'],'guided_recovery')
                self.assertTrue(result['sources'])
                self.assertEqual(model.call_args.kwargs['timeout'],6)
    def test_coverage_and_no_exhaustion(self):
        for count in range(4,21):
            session=create_session(dict(role='Analyst',resume='Used SQL',job_description='SQL and forecasting',question_limit=count))
            for number in range(1,count):
                session['question_count']=number
                q=quick_question(session,'I used SQL.')
                self.assertEqual(q['category'],session['question_plan'][number])
                self.assertNotIn(q['content'],[m['content'] for m in session['messages']])
                session['messages'].append(dict(role='assistant',**q))

    def test_followup_skipped_when_validation_described(self):
        session=create_session(dict(role='Analyst',resume='Used SQL',job_description='SQL and forecasting',question_limit=8))
        self.assertIn('check that',quick_question(session,'I built a report.')['content'])
        self.assertIn('SQL',quick_question(session,'I built a SQL report and added automated tests.')['content'])
