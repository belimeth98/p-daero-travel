from unittest.mock import patch

from django.core.cache import cache

from assistant.models import ChatMessage, ChatSession
from destinations.models import Destination

from .test_ai_proposals import ProposalApiTestCase

DETAIL = {'contentid': '900001', 'title': '서울 합성성 [유네스코 세계유산]', 'overview': '합성 설명 문장입니다. ' * 30,
          'cpyrhtDivCd': 'Type1', 'firstimage': 'http://tong.visitkorea.or.kr/cms/resource/00/synthetic.jpg'}


class PlacePreviewTests(ProposalApiTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid)
        ChatMessage.objects.create(session=self.session, sequence=1, role='ASSISTANT',
                                   content='[[합성성]]과 [[합성 공원]], [[없는곳]]을 추천해요.')
        self.url = f'/api/v1/ai/sessions/{self.session.pk}/place-preview/'

    def tour(self, key, operation, **params):
        if operation == 'searchKeyword2':
            rows = [dict(DETAIL, addr1='서울특별시 합성로'), {'contentid': '900002', 'title': '합성성박물관', 'addr1': '서울특별시'}]
            return (rows if params['keyword'] == '합성성' else []), 2
        return [DETAIL], 1

    def get(self, name):
        with patch.dict('os.environ', {'DATA_GO_KR_KEY': 'synthetic'}), \
                patch('assistant.place_preview.tour_request', side_effect=self.tour) as request:
            return self.client.get(self.url, {'name': name}), request

    def test_live_search_returns_a_short_description_and_licensed_photo_without_storing(self):
        before = Destination.objects.count()
        response, _ = self.get('합성성')
        self.assertEqual(response.status_code, 200, response.data)
        self.assertTrue(response.data['found'])
        self.assertLessEqual(len(response.data['description']), 161)
        self.assertEqual(response.data['image_license_code'], 'Type1')
        self.assertIsNone(response.data['destination_id'])
        self.assertEqual(Destination.objects.count(), before)

    def test_catalog_place_is_used_and_an_unknown_name_is_reported_as_not_found(self):
        place = Destination.objects.create(provider='KR_TOURIST_SITE', external_id='synthetic-park',
                                           city=self.seoul, name='합성공원', category_code='ATTRACTION')
        response, request = self.get('합성 공원')
        self.assertEqual(response.data['destination_id'], place.pk)
        request.assert_not_called()
        self.assertFalse(self.get('없는곳')[0].data['found'])

    def test_only_marked_names_of_the_own_session_can_be_looked_up(self):
        self.assertEqual(self.get('아무 검색어')[0].status_code, 404)
        self.client.force_login(self.other)
        self.assertEqual(self.get('합성성')[0].status_code, 404)
