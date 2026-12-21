"""Import reviewed factual candidates without replacing existing place identities."""
import json
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from destinations.catalog import CATEGORIES, DETAIL_POLICIES, catalog_policy
from destinations.city_names import canonical_city_name
from destinations.enrichment import distance_km
from destinations.models import City, Destination
from destinations.standards import fingerprint
from integrations.policies import DataUse

FIELDS = {'provider','external_id','name','name_local','address','latitude','longitude','category_code',
          'city','fetched_at','price_info','menu_info','price_source_url','price_checked_at','website_url',
          '_city_name','_province','_kind'}

def validate_candidate(row):
    if not isinstance(row,dict) or set(row)-FIELDS: raise ValueError('Unsupported candidate fields')
    provider=row.get('provider'); category=row.get('category_code'); external_id=row.get('external_id','')
    if provider not in {'TOURAPI','WIKIDATA','OFFICIAL'} or category not in CATEGORIES: raise ValueError('Unsupported source/category')
    if provider=='TOURAPI' and (not external_id.isdigit() or row['city'][0]!='KR'): raise ValueError('Invalid TourAPI identity')
    if provider=='WIKIDATA' and not (external_id.startswith('Q') and external_id[1:].isdigit()): raise ValueError('Invalid Wikidata identity')
    if provider=='OFFICIAL':
        if not external_id or len(external_id)>100 or category!='FOOD': raise ValueError('Invalid official place')
        reviewed_hosts={'www.bennelong.com.au','www.hilton.com','chacathanglong.com.vn','whdo.gov.taipei'}
        if urlsplit(row.get('website_url','')).hostname not in reviewed_hosts: raise ValueError('Unreviewed official source')
        if row.get('price_source_url') and urlsplit(row['price_source_url']).hostname not in reviewed_hosts:
            raise ValueError('Unreviewed price source')
    if len(row['city'])!=2 or not row.get('name'): raise ValueError('Missing place identity')
    for field in ('price_info','menu_info','price_source_url','price_checked_at','website_url'):
        if row.get(field) and not DETAIL_POLICIES[provider].allows(field,DataUse.PERSIST): raise ValueError('Disallowed metadata')
    for field in ('price_source_url','website_url'):
        if row.get(field):
            parsed=urlsplit(row[field])
            if parsed.scheme not in ('http','https') or not parsed.netloc or parsed.username or parsed.password:
                raise ValueError('Unsafe source link')
    for field in ('fetched_at','price_checked_at'):
        if row.get(field):
            value=parse_datetime(row[field])
            if value is None or timezone.is_naive(value): raise ValueError('Invalid timestamp')
    fields={k:v for k,v in row.items() if k not in {'city','_city_name','_province','_kind'}}
    fields['details_provider']=provider if any(row.get(k) for k in ('price_info','menu_info','website_url')) else ''
    obj=Destination(**fields)
    obj.full_clean(exclude=['city'],validate_unique=False,validate_constraints=False)
    return obj

class Command(BaseCommand):
    help='검토한 전국·해외 관광지와 음식점 후보를 기존 ID를 보존하며 추가하고 재현용 fixture를 출력합니다.'

    def add_arguments(self,parser):
        parser.add_argument('candidates',type=Path)
        parser.add_argument('--export',type=Path)

    def handle(self,*args,**options):
        try:
            rows=json.loads(options['candidates'].read_text(encoding='utf-8'))
            if not isinstance(rows,list) or not rows: raise ValueError('Empty candidates')
            validated=[(row,validate_candidate(row)) for row in rows]
        except Exception as exc:
            # Don't propagate unreviewed external text into logs.
            raise CommandError(f'수집 후보 검증에 실패했습니다 ({type(exc).__name__}). DB는 변경하지 않았습니다.') from None
        created=merged=0; touched=set(); new_cities=set(); now=timezone.now()
        with transaction.atomic():
            cities={(c.country_id,c.city_key):c for c in City.objects.all()}
            existing=list(Destination.objects.all())
            by_identity={(p.provider,p.external_id):p for p in existing}
            by_name=defaultdict(list)
            for place in existing: by_name[(place.city_id,fingerprint(place.name))].append(place)
            for row,proposed in validated:
                city_key=tuple(row['city']); city=cities.get(city_key)
                if city is None:
                    if city_key[0]!='KR' or not row.get('_city_name'): raise CommandError('도시 참조가 없습니다.')
                    city=City(country_id='KR',city_key=city_key[1],
                              name_ko=canonical_city_name('KR',city_key[1],row['_city_name'],row.get('_province')),
                              admin_area=row.get('_province'),timezone='Asia/Seoul')
                    city.full_clean(); city.save(); cities[city_key]=city; new_cities.add(city.pk)
                place=by_identity.get((proposed.provider,proposed.external_id))
                if place is None:
                    for candidate in by_name[(city.pk,fingerprint(proposed.name))]:
                        if (fingerprint(candidate.address)==fingerprint(proposed.address) and candidate.address
                            or candidate.latitude is not None and proposed.latitude is not None
                            and distance_km((float(candidate.latitude),float(candidate.longitude)),
                                            (float(proposed.latitude),float(proposed.longitude)))<.4):
                            place=candidate; break
                if place is None:
                    proposed.city=city; proposed.save(); place=proposed; created+=1
                    by_name[(city.pk,fingerprint(place.name))].append(place)
                else:
                    # Preserve favorites, itinerary FKs, manual names, categories and source identities.
                    updated=[]
                    for field in ('price_info','menu_info','price_source_url','price_checked_at','website_url'):
                        if row.get(field): setattr(place,field,getattr(proposed,field)); updated.append(field)
                    if updated:
                        place.details_provider=proposed.provider; place.updated_at=now
                        place.save(update_fields=[*updated,'details_provider','updated_at'])
                    merged+=1
                by_identity[(proposed.provider,proposed.external_id)]=place
                touched.add(place.pk)
        if options['export']:
            # Natural keys preserve stable links on a fresh installation with the base fixtures.
            payload=serializers.serialize('json',[*City.objects.filter(pk__in=new_cities).order_by('pk'),
                    *Destination.objects.filter(pk__in=touched).order_by('provider','external_id')],
                    use_natural_foreign_keys=True,use_natural_primary_keys=True,ensure_ascii=False,indent=2)
            options['export'].write_text(payload+'\n',encoding='utf-8')
        self.stdout.write(f'Created {created}, merged/reused {merged}, new cities {len(new_cities)}, touched {len(touched)}')
