from unittest.mock import patch

from assistant.consult import add_recommendations
from assistant.models import ChatMessage, ChatSession
from assistant.proposal_schema import Constraints
from destinations.models import Destination
from trips.models import Trip

from .test_ai_proposals import ProposalApiTestCase


class RecommendedPlaceTests(ProposalApiTestCase):
    def setUp(self):
        super().setUp()
        self.session = ChatSession.objects.create(user=self.user, trip_id=self.tid)
        ChatMessage.objects.create(session=self.session, sequence=1, role='ASSISTANT', content='[[예전 장소]]')
        ChatMessage.objects.create(session=self.session, sequence=2, role='ASSISTANT',
                                   content='[[합성 호수공원]], [[합성성]], [[없는곳]]을 추천해요.')
        ChatMessage.objects.create(session=self.session, sequence=3, role='ASSISTANT', content='어떤 날이 좋아요?')

    def test_latest_recommendations_enter_the_draft_constraints(self):
        park = Destination.objects.create(provider='KR_TOURIST_SITE', external_id='synthetic-lake',
                                          city=self.seoul, name='합성호수공원', category_code='ATTRACTION')
        constraints = Constraints()
        with patch('assistant.consult.kakao_confirms', side_effect=lambda city, name: name == '합성성') as kakao:
            add_recommendations(Trip.objects.get(pk=self.tid), self.session, constraints)
        self.assertEqual(constraints.required_destination_ids, [park.pk])
        self.assertEqual([place.name for place in constraints.manual_places], ['합성성'])
        self.assertNotIn('예전 장소', [call.args[1] for call in kakao.call_args_list])
