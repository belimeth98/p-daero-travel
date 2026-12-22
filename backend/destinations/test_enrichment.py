import json
import tempfile
from io import StringIO
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, SimpleTestCase
from django.utils import timezone

from assistant.proposal_schema import Constraints
from assistant.proposals import generation_context
from destinations.catalog import public_place
from destinations.enrichment import intro_facts, normalize_domestic
from destinations.models import City, Destination, Favorite


class NormalizationTests(SimpleTestCase):
    def test_short_addresses_reuse_canonical_cities_and_override_stale_region(self):
        base={'contentid':'100','contenttypeid':'12','title':'합성 공원','mapy':'36.4','mapx':'127.1'}
        self.assertEqual(normalize_domestic({**base,'addr1':'서울 중구 합성로 1','lDongRegnCd':'11'})['city'],['KR','kr-seoul'])
        self.assertEqual(normalize_domestic({**base,'addr1':'강원 강릉시 합성로 1','lDongRegnCd':'51'})['city'],['KR','kr-gangneung'])
        self.assertEqual(normalize_domestic({**base,'addr1':'경남 산청군 합성로 1','lDongRegnCd':'12'})['_province'],'경상남도')
        self.assertEqual(normalize_domestic({**base,'addr1':'김제시 죽산면 합성로 1','lDongRegnCd':'52'})['_city_name'],'전북특별자치도 김제시')
        self.assertIsNone(normalize_domestic({**base,'addr1':'제주특별자치도','lDongRegnCd':'50'}))

    def test_restaurant_and_new_province_city_are_supported(self):
        row={'contentid':'100','contenttypeid':'39','title':'합성 식당','addr1':'충청남도 공주시 합성로 1',
             'mapy':'36.4','mapx':'127.1','lDongRegnCd':'44'}
        result=normalize_domestic(row)
        self.assertEqual(result['category_code'],'FOOD')
        self.assertEqual(result['_city_name'],'충청남도 공주시')
        self.assertIsNone(normalize_domestic({**row,'mapy':'NaN'}))
        self.assertIsNone(normalize_domestic({**row,'mapy':'0'}))

    def test_fee_text_is_not_replaced_with_invented_numbers(self):
        self.assertEqual(intro_facts({'firstmenu':'비빔밥','treatmenu':'국수'},'39')['price_info'],'')
        self.assertEqual(intro_facts({'usefee':'성인 5,000원<br>어린이 무료'},'12')['price_info'],
                         '성인 5,000원 어린이 무료')
        self.assertEqual(intro_facts({'firstmenu':'국수 8,000원'},'39')['price_info'],'국수 8,000원')


class EnrichmentTests(TestCase):
    fixtures=[str(Path(settings.BASE_DIR)/'fixtures/regions.json')]

    @classmethod
    def setUpTestData(cls):
        cls.city=City.objects.create(country_id='KR',city_key='kr-seoul',name_ko='서울',timezone='Asia/Seoul')
        cls.user=get_user_model().objects.create_user(username='catalog-test',nickname='합성회원')

    def candidate(self,**kw):
        return {'provider':'TOURAPI','external_id':'321','name':'합성 식당','category_code':'FOOD',
                'address':'서울특별시 합성로 1','latitude':'37.5','longitude':'127.0',
                'city':['KR','kr-seoul'],'fetched_at':timezone.now().isoformat(),**kw}

    def run_import(self,rows):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'candidates.json';path.write_text(json.dumps(rows),encoding='utf-8')
            call_command('import_catalog_enrichment',str(path),stdout=StringIO())

    def test_import_is_idempotent_and_keeps_existing_favorite_identity(self):
        existing=Destination.objects.create(provider='KR_TOURIST_SITE',external_id='local',city=self.city,
                    name='합성식당',address='기존 수동 주소',latitude='37.5',longitude='127.0',category_code='ATTRACTION')
        Favorite.objects.create(user=self.user,destination=existing)
        row=self.candidate(menu_info='비빔밥',price_info='8,000원',
                           price_source_url='https://www.data.go.kr/data/15101578/openapi.do',
                           price_checked_at=timezone.now().isoformat())
        self.run_import([row]);self.run_import([row])
        self.assertEqual(Destination.objects.count(),1)
        existing.refresh_from_db()
        self.assertEqual(Favorite.objects.get().destination_id,existing.pk)
        self.assertEqual(existing.address,'기존 수동 주소')
        self.assertEqual(public_place(existing)['price_info'],'8,000원')
        self.assertEqual(public_place(existing)['price_status'],'PUBLISHED')

    def test_whole_batch_is_validated_before_writing(self):
        for invalid in (self.candidate(external_id='bad'),self.candidate(website_url='javascript:alert(1)'),
                        self.candidate(raw_response={'secret':'not allowed'})):
            with self.subTest(invalid=list(invalid)),self.assertRaises(CommandError):
                self.run_import([self.candidate(),invalid])
            self.assertFalse(Destination.objects.exists())

    def test_unknown_price_is_null_and_metadata_respects_source_policy(self):
        self.run_import([self.candidate()])
        place=Destination.objects.get()
        self.assertEqual(public_place(place)['price_status'],'UNKNOWN')
        place.details_provider='WIKIDATA';place.price_info='unapproved';place.menu_info='unapproved'
        self.assertIsNone(public_place(place)['price_info'])
        self.assertIsNone(public_place(place)['menu_info'])

    def test_food_filter_and_profile_preference_are_available(self):
        self.run_import([self.candidate()])
        response=self.client.get('/api/v1/destinations/',{'category':'FOOD'})
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['count'],1)
        self.client.force_login(self.user)
        # API uses PATCH plus session authentication; force_login supplies the test session.
        response=self.client.patch('/api/v1/accounts/me/travel-profile/',data=json.dumps({'preferred_categories':['FOOD']}),content_type='application/json')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.json()['preferred_categories'],['FOOD'])

    def test_candidate_pool_includes_food_outdoors_and_required_place_without_ai_export(self):
        for i in range(25):
            Destination.objects.create(provider='TOURAPI',external_id=f'm{i}',city=self.city,name=f'합성 문화{i}',category_code='CULTURE')
        food=Destination.objects.create(provider='TOURAPI',external_id='food',city=self.city,name='합성 식당',category_code='FOOD')
        nature=Destination.objects.create(provider='TOURAPI',external_id='nature',city=self.city,name='합성 공원',category_code='ATTRACTION')
        required=Destination.objects.create(provider='TOURAPI',external_id='required',city=self.city,name='필수 합성 장소',category_code='LEISURE')
        class Cities:
            def values(self,*args): return [self_city.pk]
            def values_list(self,*args,**kwargs): return [self_city.pk]
            def select_related(self,*args): return [SimpleNamespace(city_id=self_city.pk, city=self_city)]
        self_city=self.city
        trip=SimpleNamespace(user=self.user,user_id=self.user.pk,pk=0,plan_version=1,
                             cities=Cities(),duration_days=3,party_size=1,start_date=None)
        context,refs,_=generation_context(trip,Constraints(required_destination_ids=[required.pk]),[])
        self.assertEqual(len(refs),18)
        self.assertEqual(refs['D1'],required.pk)
        self.assertIn(food.pk,refs.values());self.assertIn(nature.pk,refs.values())
        self.assertNotIn(food.name,str(context));self.assertNotIn('menu_info',str(context))
