<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, initializeCsrf } from '../api/client'
import { issue } from '../api/community'
import { allRows } from '../api/viewHelpers'
import AppIcon from '../components/AppIcon.vue'
import ApiNotice from '../components/ApiNotice.vue'
import { confirmAction } from '../api/confirm'

const route = useRoute()
const router = useRouter()
const filters = { '':'전체', ACTIVE:'진행 중', UPCOMING:'예정', CLOSED:'종료', JOINED:'참여한 챌린지', MINE:'내가 만든 챌린지' }
const status = computed(() => route.query.status || '')
const page = computed(() => Math.max(1, parseInt(route.query.page) || 1))
const list = ref(null)
const detail = ref(null)
const countries = ref([])
const form = ref(null)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const problem = ref('')
let version = 0
const endpoint = id => id ? 'challenges/' + id + '/' : 'challenges/'

function listLink(status, page = 1) {
  return { name:'challenges', query:{status:status || undefined, page:page > 1 ? page : undefined} }
}
function failure(e) {
  if (e.response?.status === 401) {
    router.replace({name:'login', query:{next:route.path, status:status.value}})
    return '로그인이 필요해요.'
  }
  if (e.response?.status === 404) return '챌린지를 찾을 수 없어요.'
  return issue(e)
}
async function load() {
  const ticket = ++version
  const id = route.params.id
  loading.value = true
  list.value = detail.value = form.value = null
  error.value = problem.value = ''
  try {
    const params = id ? {} : {page:page.value, page_size:9, status:status.value || undefined}
    const { data } = await api.get(endpoint(id), { params })
    if (ticket === version) {
      if (id) detail.value = data
      else list.value = data
    }
  } catch (e) {
    if (ticket === version) error.value = failure(e)
  } finally {
    if (ticket === version) loading.value = false
  }
}
watch(() => route.fullPath, load, {immediate:true})

async function edit() {
  const ticket = version
  const row = detail.value
  problem.value = ''
  busy.value = true
  try {
    if (!countries.value.length) countries.value = await allRows('countries/')
    if (ticket !== version) return
    form.value = {
      title:row?.title || '', description:row?.description || '',
      start_date:row?.start_date || '', end_date:row?.end_date || '',
      timezone:row?.timezone || 'Asia/Seoul', target_count:row?.target_count || 3,
      country_code:row?.country_code || null,
    }
  } catch(e) {
    if (ticket === version) problem.value = failure(e)
  } finally {
    busy.value = false
  }
}
async function change(method, participation = false) {
  if (busy.value) return
  const ticket = version
  const row = detail.value
  if (method === 'delete' && !(await confirmAction(participation ? '챌린지 참여를 취소할까요?' : '이 챌린지를 삭제할까요?', participation ? '참여 취소' : '삭제'))) return
  if (busy.value) return
  busy.value = true
  problem.value = ''
  try {
    const url = endpoint(row?.id) + (participation ? 'participation/' : '')
    const data = form.value && row?.participant_count
      ? {title:form.value.title, description:form.value.description} : form.value
    await initializeCsrf()
    if (ticket !== version) return
    const result = await api.request({url, method, data:data || undefined})
    if (ticket !== version) return
    if (participation) await load()
    else if (method === 'delete') await router.replace('/challenges')
    else if (method === 'post') await router.push('/challenges/' + result.data.id)
    else {
      detail.value = result.data
      form.value = null
    }
  } catch(e) {
    if (ticket === version) problem.value = failure(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="shell challenges py-4">
    <RouterLink :to="route.params.id ? '/challenges' : '/community'" class="text-link">
      ← {{ route.params.id ? '챌린지 목록' : '커뮤니티' }}
    </RouterLink>
    <ApiNotice :loading="loading" :error="error" @retry="load"/>
    <p v-if="problem" role="alert" class="notice-panel mt-3">{{ problem }}</p>
    <form v-if="form" class="panel editor mt-4" @submit.prevent="change(detail ? 'patch' : 'post')">
      <h1 class="h3">{{ detail ? '챌린지 수정' : '챌린지 만들기' }}</h1>
      <fieldset class="d-grid gap-3" :disabled="busy">
        <label>제목<input v-model.trim="form.title" class="form-control" placeholder="예) 부산 바다 산책길 세 곳" maxlength="150" required></label>
        <label>소개<textarea v-model.trim="form.description" class="form-control" rows="4"
          placeholder="함께 도전할 여행자에게 미션을 소개해 주세요." maxlength="3000" required></textarea></label>
        <p v-if="detail?.participant_count" class="notice-panel mb-0">참여자가 있어 제목과 소개만 수정할 수 있어요.</p>
        <fieldset class="conditions" :disabled="!!detail?.participant_count">
          <label>시작일<input v-model="form.start_date" type="date" class="form-control" required></label>
          <label>종료일<input v-model="form.end_date" type="date" :min="form.start_date" class="form-control" required></label>
          <label>지역<select v-model="form.country_code" class="form-select">
            <option :value="null">모든 국가</option>
            <option v-for="c in countries" :key="c.code" :value="c.code">{{ c.name_ko }}</option>
          </select></label>
          <label>목표 관광지 수<input v-model.number="form.target_count" class="form-control" type="number" min="1" required></label>
          <label>기준 시간대<input v-model.trim="form.timezone" list="timezones" class="form-control" maxlength="64" required></label>
          <datalist id="timezones">
            <option v-for="zone in ['Asia/Seoul','Asia/Tokyo','Asia/Singapore','Asia/Taipei','Asia/Ho_Chi_Minh','America/New_York','America/Los_Angeles','Australia/Sydney','Europe/Rome','Europe/Zurich']" :key="zone" :value="zone"/>
          </datalist>
        </fieldset>
        <p class="small text-secondary">목표는 참여자에게 안내되며 달성 여부는 자동으로 판정하지 않아요.</p>
        <div class="d-flex gap-2 justify-content-end">
          <button type="button" class="btn btn-outline-secondary" @click="form = null; problem = ''">취소</button>
          <button class="btn btn-primary" :disabled="!form.title || !form.description">{{ detail ? '수정 완료' : '챌린지 등록' }}</button>
        </div>
      </fieldset>
    </form>
    <article v-else-if="detail" class="panel editor mt-4">
      <div class="d-flex gap-2 flex-wrap">
        <span class="status-tag">{{ filters[detail.status] }}</span>
        <span v-if="detail.joined" class="status-tag">{{ detail.status === 'CLOSED' ? '참여 기록' : '참여 중' }}</span>
      </div>
      <h1 class="mt-3">{{ detail.title }}</h1>
      <RouterLink :to="'/users/' + detail.creator_id">{{ detail.creator_nickname }}</RouterLink>
      <div class="goal my-4">
        <h2 class="h5"><AppIcon name="flag"/> {{ detail.country_name || '모든 국가' }} · 관광지 {{ detail.target_count }}곳 방문</h2>
        <div>{{ detail.start_date }} ~ {{ detail.end_date }} ({{ detail.timezone }})</div>
        <div class="mt-2"><AppIcon name="users" :size="18"/> {{ detail.participant_count }}명 참여</div>
      </div>
      <p class="description">{{ detail.description }}</p>
      <p class="small text-secondary">목표는 참여 안내용이며 방문 기록은 집계하지 않아요.</p>
      <div class="d-flex flex-wrap gap-2 mt-4">
        <button v-if="detail.joined" class="btn btn-outline-secondary" :disabled="busy" @click="change('delete',true)">참여 취소</button>
        <button v-else-if="detail.status === 'ACTIVE'" class="btn btn-primary" :disabled="busy" @click="change('put',true)">챌린지 참여하기</button>
        <span v-else>{{ detail.status === 'UPCOMING' ? '시작일부터 참여할 수 있어요.' : '참여 기간이 끝났어요.' }}</span>
        <template v-if="detail.is_creator">
          <button class="btn btn-outline-secondary ms-auto" :disabled="busy" @click="edit">수정</button>
          <button class="btn btn-outline-danger" :disabled="busy || detail.participant_count > 0" @click="change('delete')">삭제</button>
        </template>
      </div>
      <p v-if="detail.is_creator && detail.participant_count" class="small text-secondary mt-2">참여자가 있어 조건 변경과 삭제가 제한돼요.</p>
    </article>
    <template v-else-if="list">
      <header class="page-heading mt-4">
        <div><h1>여행 챌린지</h1><p>다른 여행자와 함께 도전할 여행 목표를 골라 보세요.</p></div>
        <button class="btn btn-primary" :disabled="busy" @click="edit"><AppIcon name="plus"/>챌린지 만들기</button>
      </header>
      <nav class="filters" aria-label="챌린지 필터">
        <RouterLink v-for="(name,code) in filters" :key="code" :to="listLink(code)"
          class="btn" :class="{'btn-primary':status === code}">{{ name }}</RouterLink>
      </nav>
      <div v-if="!list.count" class="panel text-center py-5">
        <AppIcon name="flag" :size="42"/>
        <h2 class="h4 mt-3">{{ status === 'JOINED' ? '아직 참여한 챌린지가 없어요' : '표시할 챌린지가 없어요' }}</h2>
        <RouterLink v-if="status" to="/challenges">전체 챌린지 보기</RouterLink>
        <p v-else>첫 여행 목표를 만들어 함께할 여행자를 모아 보세요.</p>
      </div>
      <div class="challenge-grid">
        <RouterLink v-for="row in list.results" :key="row.id" class="panel mission" :to="'/challenges/' + row.id">
          <div class="d-flex justify-content-between align-items-center">
            <span class="status-tag">{{ filters[row.status] }}</span>
            <strong v-if="row.joined">{{ row.status === 'CLOSED' ? '참여 기록' : '참여 중' }}</strong>
          </div>
          <h2 class="h4 mt-3">{{ row.title }}</h2>
          <p>{{ row.start_date }} ~ {{ row.end_date }}</p>
          <div class="goal mt-auto"><AppIcon name="pin" :size="19"/> {{ row.country_name || '모든 국가' }} · 관광지 {{ row.target_count }}곳</div>
          <div class="d-flex justify-content-between gap-2 mt-3"><small>{{ row.creator_nickname }}</small><small>{{ row.participant_count }}명 참여</small></div>
        </RouterLink>
      </div>
      <nav v-if="list.previous || list.next" class="d-flex justify-content-center align-items-center gap-3 mt-4">
        <RouterLink v-if="list.previous" :to="listLink(status,page-1)">이전</RouterLink>
        {{ page }} / {{ Math.ceil(list.count/9) }}
        <RouterLink v-if="list.next" :to="listLink(status,page+1)">다음</RouterLink>
      </nav>
    </template>
  </section>
</template>

<style scoped>
.challenges { max-width:1160px; overflow-wrap:anywhere }
.filters { display:flex; flex-wrap:wrap; gap:4px; border-bottom:1px solid var(--line); margin-bottom:24px }
.filters .btn { border-radius:12px 12px 0 0 }
.challenge-grid { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:18px }
.mission { display:flex; flex-direction:column; text-decoration:none; color:var(--ink) }
.mission:hover { border-color:var(--primary) }
.mission small,.mission p { color:var(--muted) }
.goal { border-radius:12px; padding:16px; background:var(--accent) }
.editor { max-width:790px; margin-inline:auto }
.description { white-space:pre-wrap; line-height:1.8 }
.conditions { display:grid; gap:16px; grid-template-columns:repeat(2,minmax(0,1fr)) }
label input,label select,label textarea { margin-top:6px }
@media(max-width:940px){ .challenge-grid { grid-template-columns:repeat(2,minmax(0,1fr)) } }
@media(max-width:660px){ .challenge-grid,.conditions { grid-template-columns:minmax(0,1fr) } .filters .btn { padding:8px; font-size:14px } }
</style>
