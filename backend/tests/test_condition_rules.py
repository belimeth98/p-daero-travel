from django.test import SimpleTestCase

from assistant.condition_rules import is_smalltalk, local_place_filter, security_cancelled, security_requested
from assistant.consult import Conditions


class ConditionRuleTests(SimpleTestCase):
    def test_exact_greeting_ignores_spacing_case_and_punctuation(self):
        for text in ['안녕하세요!', ' 안녕 하세요 ~ ', 'HELLO!!', '감사합니다']:
            self.assertTrue(is_smalltalk(text), text)
        for text in ['안녕하세요 숲에 가고 싶어요', '안녕 전망대', '사진 찍기 좋은 곳']:
            self.assertFalse(is_smalltalk(text), text)
        self.assertEqual(Conditions(notes=['안녕하세요', '숲 위주']).notes, ['숲 위주'])

    def test_security_theme_is_optional_and_honors_explicit_negation(self):
        self.assertTrue(security_requested('북한 관련된 곳도 추천해줘'))
        self.assertTrue(security_requested('DMZ 관광 위주'))
        for text in ['북한 말고 자연', 'DMZ 제외', '통일 관광은 빼줘']:
            self.assertTrue(security_cancelled(text), text)
            self.assertIsNone(local_place_filter([text]))
        self.assertIsNone(local_place_filter(['자연 경관']))
        self.assertIsNotNone(local_place_filter(['안보·통일 관련 관광지']))
