import hashlib
import json
import os
from collections import Counter, defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from destinations.enrichment import (CollectionError, collect_domestic, collect_overseas,
                                     intro_facts, plain, tour_request)
from destinations.models import City


class Command(BaseCommand):
    help='전국 관광지·레포츠·음식점과 등록 해외 도시의 사실 정보를 수집합니다. DB는 변경하지 않습니다.'

    def add_arguments(self,parser):
        parser.add_argument('--output',type=Path,default=Path('fixtures/catalog_candidates.json'))
        parser.add_argument('--per-city-category',type=int,default=12)
        parser.add_argument('--details-limit',type=int,default=750)
        parser.add_argument('--skip-overseas',action='store_true')

    def handle(self,*args,**options):
        key=os.environ.get('DATA_GO_KR_KEY','').strip()
        if not key: raise CommandError('backend/.env에 DATA_GO_KR_KEY를 설정하세요.')
        if not 1<=options['per_city_category']<=30 or not 0<=options['details_limit']<=1000:
            raise CommandError('도시·유형별 1~30건, 상세조회 0~1000회 범위를 사용하세요.')
        stamp=timezone.now().isoformat()
        def emit(message,**kwargs): self.stdout.write(message)
        try:
            rows,manifest=collect_domestic(key,options['per_city_category'],emit=emit)
            groups=defaultdict(list)
            for item in rows:
                item['fetched_at']=stamp
                groups[tuple(item['city'])].append(item)
            todo=[]
            for kind in ('39','14','12','28'):
                for group in groups.values():
                    item=next((r for r in group if r['_kind']==kind),None)
                    if item: todo.append(item)
            checked=0
            for item in todo[:options['details_limit']]:
                kind=item['_kind']
                intro,_=tour_request(key,'detailIntro2',contentId=item['external_id'],contentTypeId=kind)
                if intro: item.update(intro_facts(intro[0],kind))
                if kind in ('12','28','39'):
                    details,_=tour_request(key,'detailInfo2',contentId=item['external_id'],contentTypeId=kind,numOfRows=100)
                    fees=[]
                    for detail in details:
                        label,text=plain(detail.get('infoname')),plain(detail.get('infotext'))
                        if any(t in label for t in ('요금','가격','입장료','이용료','메뉴')) and ('원' in text or '무료' in text):
                            fees.append(label+' · '+text)
                    if fees:item['price_info']=plain(' / '.join(fees))
                if item.get('price_info') or item.get('menu_info'):
                    item.update(price_source_url='https://www.data.go.kr/data/15101578/openapi.do',price_checked_at=stamp)
                checked+=1
                if checked%50==0:self.stdout.write(f'상세 조회 {checked}건')
            skipped=[]
            if not options['skip_overseas']:
                cities=list(City.objects.filter(country_id__in=['US','JP','AU','IT','CH','SG','TW','VN'],
                            is_enabled=True,latitude__isnull=False,longitude__isnull=False).values(
                            'city_key','country_id','latitude','longitude'))
                overseas,skipped=collect_overseas(cities,emit=emit)
                for item in overseas:item['fetched_at']=stamp
                rows.extend(overseas)
                # Reviewed official facts have their own original verification timestamps.
                rows.extend(json.loads((Path(settings.BASE_DIR)/'fixtures/official_food_facts.json').read_text(encoding='utf-8')))
        except CollectionError as exc:
            raise CommandError(str(exc)) from None
        encoded=(json.dumps(rows,ensure_ascii=False,indent=2)+'\n').encode('utf-8')
        output=options['output'];output.parent.mkdir(parents=True,exist_ok=True)
        output.write_bytes(encoded)
        manifest.update(collected_at=stamp,sha256=hashlib.sha256(encoded).hexdigest(),
            categories=dict(Counter(r['category_code'] for r in rows)),
            providers=dict(Counter(r['provider'] for r in rows)),details_checked=checked,
            published_fee_records=sum(bool(r.get('price_info')) for r in rows),
            overseas_skipped_terms=skipped,excluded_fields=['photos','overview','raw_response'],
            price_note='Published text only. Unknown prices are not zero or guaranteed budget amounts.')
        output.with_suffix('.manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        self.stdout.write(f'수집 후보 {len(rows)}건. 검토 후 import_catalog_enrichment로 반영하세요.')
