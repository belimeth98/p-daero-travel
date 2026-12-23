from datetime import timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.utils import timezone

from assistant.models import AIProposal, ChatMessage, ChatSession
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

    def use_cities(self, *cities):
        self.trip = self.create_trip(city_ids=[city.pk for city in cities])
        self.tid = self.trip['id']
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid)
        ChatMessage.objects.create(session=self.session, sequence=1, role='ASSISTANT',
                                   content='[[없는곳]]과 [[도쿄 없는곳]]을 추천해요.')
        self.url = f'/api/v1/ai/sessions/{self.session.pk}/place-preview/'

    def test_unknown_domestic_place_keeps_its_korean_map_context(self):
        response, _ = self.get('없는곳')
        self.assertFalse(response.data['found'])
        self.assertEqual(response.data['country_code'], 'KR')
        self.assertEqual(response.data['city_name'], '서울')

    def test_unknown_overseas_place_keeps_its_map_context_without_domestic_lookup(self):
        self.use_cities(self.tokyo)
        with patch('assistant.place_preview.search_content') as search:
            response, request = self.get('없는곳')
        self.assertFalse(response.data['found'])
        self.assertEqual(response.data['country_code'], 'JP')
        self.assertEqual(response.data['city_name'], '도쿄')
        search.assert_not_called()
        request.assert_not_called()

    def test_overseas_catalog_place_with_missing_content_returns_its_city(self):
        self.use_cities(self.tokyo)
        place = Destination.objects.create(provider='WIKIDATA', external_id='Q999999999',
                                           city=self.tokyo, name='없는곳', category_code='ATTRACTION')
        response, request = self.get('없는곳')
        self.assertEqual(response.data['destination_id'], place.pk)
        self.assertEqual(response.data['country_code'], 'JP')
        self.assertEqual(response.data['city_name'], '도쿄')
        self.assertFalse(response.data['description'])
        self.assertFalse(response.data['image_url'])
        request.assert_not_called()

    def test_mixed_trip_uses_saved_itinerary_city_for_unknown_place(self):
        self.use_cities(self.seoul, self.tokyo)
        self.itinerary(city=self.tokyo, title='없는곳')
        response, request = self.get('없는곳')
        self.assertEqual(response.data['country_code'], 'JP')
        self.assertEqual(response.data['city_name'], '도쿄')
        request.assert_not_called()

    def test_mixed_trip_uses_manual_draft_city_for_unknown_place(self):
        self.use_cities(self.seoul, self.tokyo)
        AIProposal.objects.create(trip_id=self.tid, request_type='GENERATE', base_plan_version=1,
                                  status='VALIDATED', expires_at=timezone.now() + timedelta(minutes=30),
                                  candidates=[{'changes': [{'manual_place': None}, {'manual_place': {
                                      'name': '없는곳', 'city_id': self.tokyo.pk}}]}])
        response, request = self.get('없는곳')
        self.assertEqual(response.data['country_code'], 'JP')
        self.assertEqual(response.data['city_name'], '도쿄')
        request.assert_not_called()

    def test_city_prefix_disambiguates_a_mixed_trip(self):
        self.use_cities(self.seoul, self.tokyo)
        response, request = self.get('도쿄 없는곳')
        self.assertEqual(response.data['country_code'], 'JP')
        self.assertEqual(response.data['city_name'], '도쿄')
        request.assert_not_called()

    def test_mixed_trip_does_not_guess_a_korean_city_for_unknown_name(self):
        self.use_cities(self.seoul, self.tokyo)
        with patch('assistant.place_preview.search_content') as search:
            response, request = self.get('없는곳')
        self.assertIsNone(response.data['country_code'])
        self.assertEqual(response.data['city_name'], '')
        search.assert_not_called()
        request.assert_not_called()
