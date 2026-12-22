from django.test import TestCase

from assistant.condition_matching import MENU_THEMES, UnmatchedConditions, grounded_notes, matching_place_filter, theme_options
from destinations.models import City, Country, Currency, Destination


class CatalogConditionMatchingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        currency = Currency.objects.create(code='KRW', name='합성 원', minor_units=0)
        country = Country.objects.create(code='KR', name_ko='합성 한국', default_currency=currency)
        cls.city = City.objects.create(country=country, city_key='synthetic', name_ko='합성시', timezone='Asia/Seoul')
        cls.rows = Destination.objects
        for index, (name, category) in enumerate([
            ('합성 바다해변', 'ATTRACTION'), ('합성 푸른숲', 'ATTRACTION'), ('합성 호수공원', 'ATTRACTION'),
            ('합성 고성문화원', 'CULTURE'), ('합성 통일전망대', 'CULTURE'), ('합성 박물관', 'CULTURE'),
            ('합성 미술관', 'CULTURE'), ('합성 음식점', 'FOOD'), ('합성 천문대', 'ATTRACTION'),
            ('합성 전망대', 'ATTRACTION'), ('합성 산책로', 'LEISURE'), ('합성 카페', 'FOOD'),
            ('합성 어린이과학관', 'CULTURE'),
        ]):
            Destination.objects.create(provider='TOURAPI', external_id=f'synthetic-match-{index}',
                city=cls.city, name=name, category_code=category)

    def selected(self, *notes):
        query = matching_place_filter(list(notes), self.rows.all())
        return set(self.rows.filter(query).values_list('name', flat=True)) if query is not None else None

    def test_unknown_notes_are_not_masked_by_valid_themes_or_logistics(self):
        for notes in [('가나다라마바사',), ('ㅋㅋㅋㅋ',), ('asdfqwer',), ('가나다라마바사', '박물관'),
                      ('여유로운 일정', '가나다라마바사'), ('박물관 가나다라마',), ('여행 추천',),
                      ('숲 ㅋㅋㅋ',), ('자연 asdfqwer',)]:
            with self.subTest(notes=notes), self.assertRaises(UnmatchedConditions):
                self.selected(*notes)

    def test_topics_restrict_candidates_instead_of_using_regional_defaults(self):
        self.assertEqual(self.selected('숲과 호수 위주'), {'합성 푸른숲', '합성 호수공원'})
        self.assertEqual(self.selected('자연 경관 숲과 호수 위주'), {'합성 푸른숲', '합성 호수공원'})
        self.assertEqual(self.selected('박물관이나 미술관 추천해줘'), {'합성 박물관', '합성 미술관'})
        self.assertEqual(self.selected('문화시설'), {'합성 고성문화원', '합성 통일전망대', '합성 박물관', '합성 미술관', '합성 어린이과학관'})
        self.assertEqual(self.selected('북한 관련 관광지'), {'합성 통일전망대'})
        self.assertEqual(self.selected('천문대 위주로'), {'합성 천문대'})
        self.assertEqual(self.selected('음식점'), {'합성 음식점', '합성 카페'})

    def test_compound_place_name_is_not_broadened_to_a_category(self):
        self.assertEqual(self.selected('합성 고성문화원 추천해줘'), {'합성 고성문화원'})

    def test_supported_logistics_do_not_claim_unavailable_place_properties(self):
        for note in ['여유로운 일정', '오전은 천천히', '도보 적게', '여자친구와 둘이 여행', '남은 일정을 늦춰 주세요']:
            self.assertIsNone(self.selected(note), note)
        for note in ['무료 박물관', '박물관 제외', '휠체어 가능', '오전 영업']:
            with self.subTest(note=note), self.assertRaises(UnmatchedConditions):
                self.selected(note)

    def test_no_theme_matches_or_conflicting_notes_require_clarification(self):
        for notes in [('빙하',), ('빙하 전망대',)]:
            with self.subTest(notes=notes), self.assertRaises(UnmatchedConditions):
                self.selected(*notes)

    def test_separate_conditions_are_alternatives(self):
        self.assertEqual(self.selected('바다', '숲'), {'합성 바다해변', '합성 푸른숲'})
        self.assertEqual(self.selected('음식점', '바다'), {'합성 음식점', '합성 카페', '합성 바다해변'})

    def test_the_search_is_scoped_to_the_supplied_available_catalog(self):
        with self.assertRaises(UnmatchedConditions):
            matching_place_filter(['호수'], self.rows.exclude(name='합성 호수공원'))

    def test_photography_aliases_and_spacing_have_the_same_candidates(self):
        expected = self.selected('자연 경관')
        self.assertIn('합성 전망대', expected)
        self.assertNotIn('합성 음식점', expected)
        for note in ['사진명소', '사진 명소', '사진 찍기 좋은 곳', '사진을 찍기 좋은 곳',
                     '포토존', '포토 존', '인생샷', '인생 샷', '사진 잘 나오는 곳',
                     '사진이 잘 나오는 곳', '사진 찍을 수 있는 곳', '사진 명소를 추천해 주세요']:
            self.assertEqual(self.selected(note), expected, note)

    def test_ordinary_preferences_are_not_treated_as_literal_place_names(self):
        for note in ['힐링', '힐링 여행', '힐링하고 싶어', '휴식', '경치 좋은 곳', '뷰 좋은 곳',
                     '데이트', '감성', '조용한 곳', '사람이 적은 곳', '사람이 많지 않은 곳', '붐비지 않는 곳', '산책하기 좋은 곳',
                     '야경 명소', '노을 명소', '역사 관광지', '실내 관광지', '야외 관광지',
                     '비 오는 날', '아이와 가기 좋은 곳']:
            self.assertTrue(self.selected(note), note)
        self.assertEqual(self.selected('감성 카페'), {'합성 카페'})
        self.assertEqual(self.selected('카페 투어'), {'합성 카페'})
        self.assertEqual(self.selected('맛있는 음식'), {'합성 음식점', '합성 카페'})
        self.assertEqual(self.selected('사진 찍기 좋은 카페'), {'합성 카페'})
        self.assertEqual(self.selected('아이와 가기 좋은 곳'), {'합성 호수공원', '합성 박물관', '합성 어린이과학관'})

    def test_valid_photo_preference_still_requires_candidates_and_cannot_mask_noise(self):
        for note in ['사진명소 가나다라마', '사진 명소 asdfqwer', '힐링 ㅋㅋㅋ']:
            with self.subTest(note=note), self.assertRaises(UnmatchedConditions):
                self.selected(note)
        with self.assertRaises(UnmatchedConditions):
            matching_place_filter(['사진 명소'], self.rows.filter(name='합성 음식점'))

    def test_menu_choices_combine_places_of_different_themes(self):
        self.assertEqual(self.selected('숲·호수', '바다·해변', '음식점'),
            {'합성 푸른숲', '합성 호수공원', '합성 바다해변', '합성 음식점', '합성 카페'})
        with self.assertRaises(UnmatchedConditions):
            self.selected('숲·호수', '바다·해변', '음식점', '문화·전시')
        with self.assertRaises(UnmatchedConditions):
            self.selected('숲·호수', '가나다라마바사')

    def test_menu_availability_is_scoped_and_a_missing_choice_cannot_be_masked(self):
        rows = self.rows.filter(name='합성 음식점')
        options = theme_options(rows)
        self.assertEqual({row['value'] for row in options}, set(MENU_THEMES))
        available = {row['value'] for row in options if row['available']}
        self.assertEqual(available, {'음식점'})
        with self.assertRaises(UnmatchedConditions):
            matching_place_filter(['음식점', '숲·호수'], rows)

    def test_requests_in_chat_become_theme_conditions(self):
        rows = self.rows.all()
        self.assertEqual(grounded_notes([], '합성에서 사진 찍을 만한 곳으로 추천해줘', rows), (['사진·풍경'], False))
        self.assertEqual(grounded_notes([], '문화재 같은 것들을 구경할 수 있는 곳 추천해줘', rows), (['역사·유적'], False))
        for message in ['실버팰리스 초반에 주인공 죽는다', '바다는 빼고 추천해줘', '사진 정리했어']:
            self.assertEqual(grounded_notes([], message, rows), ([], False), message)

    def test_earlier_requests_are_collected_only_when_asked_for(self):
        rows = self.rows.all()
        earlier = ['합성에서 사진 찍을 만한 곳 추천해줘', '실버팰리스 초반에 주인공 죽는다', '문화재 구경할 곳 추천해줘']
        self.assertEqual(grounded_notes([], '내가 위에 물어봤던 두개를 조건으로 넣어줘', rows, earlier=earlier),
                         (['사진·풍경', '역사·유적'], False))
        self.assertEqual(grounded_notes([], '고마워', rows, earlier=earlier), ([], False))

    def test_one_unreadable_note_does_not_discard_the_others(self):
        rows = self.rows.all()
        notes, rejected = grounded_notes(['가나다라마바사', '합성 박물관', '문화재 관람 좋아'], '', rows, ['합성시'])
        self.assertTrue(rejected)
        self.assertIn('역사·유적', notes)
        self.assertNotIn('가나다라마바사', notes)
