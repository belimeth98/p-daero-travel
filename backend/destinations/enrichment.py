"""Factual TourAPI/Wikidata catalog enrichment. No photos, raw exports or AI export."""
import hashlib
import html
import json
import math
import os
import re
import time
from collections import Counter, defaultdict
from decimal import Decimal
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, unquote
from urllib.request import Request, build_opener

from .standards import CITIES, fingerprint
from .tourapi import CollectionError, CollectionLimitError, NoRedirect

TYPE_MAP = {'12': 'ATTRACTION', '14': 'CULTURE', '28': 'LEISURE', '39': 'FOOD'}
PROVINCES = {'11':'서울특별시','26':'부산광역시','27':'대구광역시','28':'인천광역시',
             '29':'광주광역시','30':'대전광역시','31':'울산광역시','36':'세종특별자치시',
             '41':'경기도','43':'충청북도','44':'충청남도','46':'전라남도','47':'경상북도',
             '48':'경상남도','50':'제주특별자치도','51':'강원특별자치도','52':'전북특별자치도'}
PROVINCES.update({'12':'전남광주통합특별시','36110':'세종특별자치시'})

def plain(value, limit=2000):
    text = html.unescape(re.sub(r'<[^>]*>', ' ', str(value or '')))
    return ' '.join(text.split())[:limit]

def tour_request(key, operation, *, timeout=30, attempts=3, **params):
    params = {'serviceKey': unquote(key), 'MobileOS':'ETC', 'MobileApp':'Pdaero',
              '_type':'json', 'numOfRows':1000, 'pageNo':1, **params}
    request = Request('https://apis.data.go.kr/B551011/KorService2/'+operation+'?'+urlencode(params),
                      headers={'User-Agent':'Pdaero/1.0'})
    for attempt in range(attempts):
        try:
            with build_opener(NoRedirect()).open(request, timeout=timeout) as response:
                raw = response.read(16*1024*1024+1)
            if len(raw)>16*1024*1024: raise CollectionError('TourAPI response size exceeded')
            if b'LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR' in raw:
                raise CollectionLimitError('TourAPI request quota exhausted')
            result = json.loads(raw)['response']
            if str(result['header']['resultCode']) == '22':
                raise CollectionLimitError('TourAPI request quota exhausted')
            if str(result['header']['resultCode']) not in {'0','00','0000'}:
                raise CollectionError('TourAPI rejected request; check approval and quota')
            body = result['body']; rows = (body.get('items') or {}).get('item',[])
            if isinstance(rows,dict): rows=[rows]
            if not isinstance(rows,list): raise ValueError
            return rows, int(body.get('totalCount',len(rows)))
        except HTTPError as exc:
            if exc.code == 429:
                raise CollectionLimitError('TourAPI request limit reached (HTTP 429)') from None
            if exc.code in (429,500,502,503,504) and attempt<attempts-1:
                time.sleep(1+attempt); continue
            raise CollectionError(f'TourAPI HTTP {exc.code}') from None
        except (URLError,TimeoutError,OSError,KeyError,ValueError,TypeError):
            if attempt<attempts-1: time.sleep(1+attempt); continue
            raise CollectionError('TourAPI unavailable or invalid response') from None

def domestic_city(row):
    address=plain(row.get('addr1'),500)
    address=address.replace('강원도 ','강원특별자치도 ').replace('전라북도 ','전북특별자치도 ')
    parts=address.split()
    if not parts: return None
    aliases={'서울':'서울특별시','부산':'부산광역시','대구':'대구광역시','인천':'인천광역시',
             '광주':'광주광역시','대전':'대전광역시','울산':'울산광역시','세종':'세종특별자치시',
             '경기':'경기도','강원':'강원특별자치도','충북':'충청북도','충남':'충청남도',
             '전북':'전북특별자치도','전남':'전남광주통합특별시','경북':'경상북도',
             '경남':'경상남도','제주':'제주특별자치도'}
    parts[0]=aliases.get(parts[0],parts[0]);address=' '.join(parts)
    for prefix,(suffix,*_) in CITIES.items():
        if address==prefix or address.startswith(prefix+' '):
            return 'kr-'+suffix,prefix,prefix.split()[0]
    region=str(row.get('lDongRegnCd') or '')
    # An explicit address takes precedence over a stale/mistagged API region code.
    province=next((p for p in PROVINCES.values() if address==p or address.startswith(p+' ')),None)
    if not province: province=PROVINCES.get(region)
    if not province: return None
    parts=address.split()
    if province=='전남광주통합특별시' and len(parts)>1 and parts[1] in ('동구','서구','남구','북구','광산구'):
        return 'kr-gwangju','광주',province
    municipality=parts[1] if len(parts)>1 and parts[1].endswith(('시','군')) else None
    if parts[0].endswith(('시','군')) and parts[0]!=province: municipality=parts[0]
    if municipality is None: return None
    key='kr-local-'+hashlib.sha256((province+' '+municipality).encode()).hexdigest()[:12]
    return key, province+' '+municipality if municipality!=province else province,province

def normalize_domestic(row):
    kind=str(row.get('contenttypeid','')); identifier=str(row.get('contentid',''))
    name=plain(row.get('title'),200); address=plain(' '.join(str(row.get(k) or '') for k in ('addr1','addr2')),500)
    city=domestic_city(row)
    if kind not in TYPE_MAP or not identifier.isdigit() or not name or not address or not city: return None
    if any(term in name for term in ('폐업','폐관','조성중','개장예정')): return None
    try:
        lat,lng=Decimal(str(row['mapy'])),Decimal(str(row['mapx']))
        if not lat.is_finite() or not lng.is_finite() or not (33<=lat<=39.5 and 124<=lng<=132): return None
    except (KeyError,ValueError,ArithmeticError): return None
    return {'provider':'TOURAPI','external_id':identifier,'name':name,'address':address,
            'latitude':str(lat.quantize(Decimal('.000001'))),'longitude':str(lng.quantize(Decimal('.000001'))),
            'category_code':TYPE_MAP[kind],'city':['KR',city[0]],'_city_name':city[1],
            '_province':city[2],'_kind':kind}

def intro_facts(row, kind):
    # Only menu labels and published admission/usage fees; never parse into invented per-person amounts.
    menu=plain(' / '.join(dict.fromkeys(plain(row.get(k)) for k in ('firstmenu','treatmenu')
                                       if plain(row.get(k))))) if kind=='39' else ''
    fee=plain(' / '.join(plain(row.get(k)) for k in ('usefee','usefeeleports')
                        if plain(row.get(k)))) if kind!='39' else ''
    if kind=='39' and re.search(r'\d[\d,]*\s*원',menu): fee=menu
    return {'menu_info':menu,'price_info':fee}

def collect_domestic(key, per_city, emit=print):
    selected={}; counts=Counter(); totals={}; examined=0
    codes,_=tour_request(key,'ldongCode2',numOfRows=100)
    PROVINCES.update({str(row['code']):plain(row['name'],80) for row in codes})
    # Read the complete national list before applying city/category caps, so later cities are included.
    for kind in ('12','28','39','14'):
        page=1
        while True:
            rows,total=tour_request(key,'areaBasedList2',contentTypeId=kind,pageNo=page)
            totals[kind]=total; examined+=len(rows)
            for row in rows:
                item=normalize_domestic(row)
                if not item: continue
                group=tuple(item['city'])+(item['category_code'],)
                if counts[group]>=per_city: continue
                dedupe=(tuple(item['city']),fingerprint(item['name']),fingerprint(item['address']))
                if dedupe in selected: continue
                selected[dedupe]=item; counts[group]+=1
            emit(f'TOURAPI type={kind} page={page} examined={examined} selected={len(selected)}',flush=True)
            if not rows or page*1000>=total: break
            page+=1
            if page>100: raise CollectionError('TourAPI pagination safety limit reached')
    return list(selected.values()),{'national_totals':totals,'rows_examined':examined}

def distance_km(a,b):
    lat1,lon1,lat2,lon2=map(math.radians,(*a,*b))
    x=math.sin((lat2-lat1)/2)**2+math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 6371*2*math.asin(min(1,math.sqrt(x)))

def wd_user_agent():
    # Wikimedia asks for a contact in the User-Agent; the address stays out of Git.
    contact=os.environ.get('TEAM_EMAIL','').strip() or 'educational travel project'
    return f'PdaeroEducationalCatalog/1.0 ({contact})'

def wd_request(params):
    request=Request('https://www.wikidata.org/w/api.php?'+urlencode({**params,'format':'json'}),
                    headers={'User-Agent':wd_user_agent()})
    try:
        with build_opener(NoRedirect()).open(request,timeout=25) as response:
            result=json.load(response)
        if 'error' in result: raise ValueError
        return result
    except (HTTPError,URLError,OSError,ValueError):
        raise CollectionError('Wikidata unavailable or invalid response') from None

def collect_overseas(cities,emit=print):
    """Batch English Wikipedia sitelinks, then accept only geolocated Wikidata facts."""
    by_key={c['city_key']:c for c in cities}
    # Exact sitelinks avoid ambiguous search hits and keep the number of requests small.
    titles={
      'jp-tokyo':(['Sensō-ji','Meiji Shrine','Shinjuku Gyoen','Ueno Park','Yoyogi Park','Tokyo Tower'],['Sukiyabashi Jiro']),
      'us-new-york':(['Central Park','Brooklyn Bridge','Times Square','High Line','Statue of Liberty','Bryant Park'],["Katz's Delicatessen",'Le Bernardin','Keens Steakhouse']),
      'au-sydney':(['Royal Botanic Garden, Sydney','Bondi Beach','Darling Harbour','Taronga Zoo','Sydney Tower'],[]),
      'it-rome':(['Trevi Fountain','Pantheon, Rome','Piazza Navona','Villa Borghese gardens','Spanish Steps'],[]),
      'ch-zurich':(['Grossmünster','Lindenhof hill','Uetliberg','Botanical Garden of the University of Zurich'],['Kronenhalle']),
      'sg-singapore':(['Gardens by the Bay','Marina Bay Sands','Merlion Park','Singapore Botanic Gardens','Sentosa'],['Lau Pa Sat','Maxwell Food Centre','Odette (restaurant)']),
      'tw-taipei':(['Chiang Kai-shek Memorial Hall','Taipei Zoo','Daan Forest Park','Beitou Hot Spring Museum'],[]),
      'vn-hanoi':(['Temple of Literature, Hanoi','Hoàn Kiếm Lake','Trấn Quốc Pagoda','Hanoi Opera House','Ho Chi Minh Mausoleum'],[]),
    }
    jobs=[(key,category,title) for key,groups in titles.items() if key in by_key
          for category,terms in zip(('ATTRACTION','FOOD'),groups) for title in terms]
    items=[];failures=[];seen=set()
    for offset in range(0,len(jobs),40):
        batch=jobs[offset:offset+40]
        data=wd_request({'action':'wbgetentities','sites':'enwiki','titles':'|'.join(t for _,_,t in batch),
                         'props':'labels|claims|sitelinks','languages':'ko|en'})
        for key,category,title in batch:
            entity=next((v for v in data.get('entities',{}).values()
                         if v.get('sitelinks',{}).get('enwiki',{}).get('title')==title),None)
            if not entity: failures.append(title);continue
            claims=entity.get('claims',{})
            if any(claims.get(p) for p in ('P576','P3999')): failures.append(title);continue
            point=next((s['mainsnak'].get('datavalue',{}).get('value')
                        for s in claims.get('P625',[]) if s.get('rank')!='deprecated'),None)
            city=by_key[key]
            if (not isinstance(point,dict) or distance_km(
                    (float(city['latitude']),float(city['longitude'])),
                    (point['latitude'],point['longitude']))>35): failures.append(title);continue
            if entity['id'] in seen: continue
            labels=entity.get('labels',{}); en=labels.get('en',{}).get('value','')
            name=en if category=='FOOD' else labels.get('ko',labels.get('en',{})).get('value')
            if not name: failures.append(title);continue
            item={'provider':'WIKIDATA','external_id':entity['id'],'name':name[:200],'name_local':en[:200],
                  'category_code':category,'latitude':f"{point['latitude']:.6f}",
                  'longitude':f"{point['longitude']:.6f}",'city':[city['country_id'],key]}
            website=next((s['mainsnak'].get('datavalue',{}).get('value')
                          for s in claims.get('P856',[]) if s.get('rank')!='deprecated'),None)
            if isinstance(website,str) and website.startswith(('http://','https://')) and len(website)<=500:
                item['website_url']=website
            items.append(item);seen.add(entity['id'])
        emit(f'WIKIDATA batch={offset//40+1} collected={len(items)}',flush=True)
    return items,failures
