<script setup>
import AppIcon from './AppIcon.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, initializeCsrf } from '../api/client'
import { categoryLabel, dateLabel, issue } from '../api/community'
import ApiNotice from './ApiNotice.vue'
import MemberAvatar from './MemberAvatar.vue'

// Own-activity tabs for 프로필 관리: 내가 쓴 글 / 공유 코스 / 팔로워 / 팔로잉.
const props = defineProps({ userId: { type: Number, required: true } })
const emit = defineEmits(['counts'])
const route = useRoute()
const router = useRouter()
const tabs = { posts: '내가 쓴 글', courses: '공유 코스', followers: '팔로워', following: '팔로잉' }
const countKey = { posts: 'post_count', courses: 'course_count', followers: 'follower_count', following: 'following_count' }
const tab = computed(() => Object.hasOwn(tabs, route.query.tab) ? route.query.tab : 'posts')
const people = computed(() => ['followers', 'following'].includes(tab.value))
const page = computed(() => Math.max(1, parseInt(route.query.page) || 1))
const member = ref(null)
const data = ref(null)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
let version = 0

function select(name, number = 1) {
  router.push({ path: route.path, query: { tab: name, page: number } })
}

async function load() {
  const ticket = ++version
  loading.value = true
  error.value = ''
  data.value = null
  try {
    const profile = await api.get('users/' + props.userId + '/')
    if (ticket !== version) return
    member.value = profile.data
    emit('counts', profile.data)
    const params = { page: page.value, page_size: 10 }
    if (!people.value) params.author_id = props.userId
    const root = people.value ? 'users/' + props.userId + '/' : ''
    const result = await api.get(root + tab.value + '/', { params })
    if (ticket === version) data.value = result.data
  } catch (e) {
    if (ticket === version) error.value = issue(e)
  } finally {
    if (ticket === version) loading.value = false
  }
}
watch(() => [route.query.tab, route.query.page, props.userId], load, { immediate: true })

async function follow(user) {
  const ticket = version
  busy.value = true
  try {
    await initializeCsrf()
    await api.request({ method: user.following ? 'delete' : 'put', url: 'users/' + user.id + '/follow/' })
    if (ticket !== version) return
    if (tab.value === 'following' && user.following && data.value.results.length === 1 && page.value > 1) {
      select(tab.value, page.value - 1)
    } else await load()
  } catch (e) {
    if (ticket === version) error.value = issue(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-if="member" class="profile-activity">
    <nav class="activity-tabs" aria-label="내 활동 메뉴">
      <button v-for="(name, key) in tabs" :key="key" class="btn" :class="{ 'btn-primary': key === tab }"
        :aria-pressed="key === tab" type="button" @click="select(key)">{{ name }} {{ member[countKey[key]] }}</button>
    </nav>
    <ApiNotice :error="error" :loading="loading" @retry="load" />
    <div v-if="data && !loading" class="panel">
      <p v-if="!data.count" class="text-center text-secondary my-4">
        {{ people ? '목록에 표시할 여행자가 없어요.' : '아직 공개된 내용이 없어요.' }}
      </p>
      <template v-if="people">
        <div v-for="user in data.results" :key="user.id" class="entry person">
          <RouterLink :to="'/users/' + user.id" class="member-link"><MemberAvatar :src="user.avatar_url" :size="58" /><span>{{ user.nickname }}</span></RouterLink>
          <button v-if="user.id !== props.userId" class="btn btn-outline-secondary btn-sm" type="button"
            :disabled="busy" @click="follow(user)">{{ user.following ? '팔로우 취소' : '팔로우' }}</button>
        </div>
      </template>
      <template v-else>
        <RouterLink v-for="row in data.results" :key="row.id" class="entry"
          :to="(tab === 'courses' ? '/courses/' : '/community/') + row.id">
          <span class="entry-title">
            <AppIcon v-if="tab === 'courses'" name="route" :size="22" />
            <span v-if="tab === 'posts'" class="status-tag">{{ categoryLabel(row) }}</span>
            <strong>{{ row.title }}</strong>
          </span>
          <small><template v-if="tab === 'courses'">장소 {{ row.place_count }}곳 · </template>{{ row.duration_days ? row.duration_days + '일 코스' : '좋아요 ' + row.like_count }}
            · {{ dateLabel(row.created_at || row.published_at) }}</small>
        </RouterLink>
      </template>
      <nav v-if="data.previous || data.next" class="d-flex align-items-center justify-content-center gap-3 mt-3">
        <button class="btn btn-outline-secondary" type="button" :disabled="!data.previous" @click="select(tab, page - 1)">이전</button>
        {{ page }} / {{ Math.ceil(data.count / 10) }}
        <button class="btn btn-outline-secondary" type="button" :disabled="!data.next" @click="select(tab, page + 1)">다음</button>
      </nav>
    </div>
  </div>
</template>

<style scoped>
.activity-tabs, .entry { display: flex; flex-wrap: wrap; align-items: center; gap: 16px }
.activity-tabs { margin: 28px 0 18px; gap: 6px; border-bottom: 1px solid var(--line) }
.activity-tabs .btn { border-radius: 12px 12px 0 0 }
.entry { padding: 18px 0; justify-content: space-between; color: var(--ink); text-decoration: none; overflow-wrap: anywhere }
.entry + .entry { border-top: 1px solid var(--line) }
.entry:hover strong { text-decoration: underline }
.entry small { color: var(--muted) }
@media (max-width: 560px) { .activity-tabs .btn { font-size: 14px; padding: 9px 6px } }
.member-link { display:flex; align-items:center; gap:22px; min-width:0; color:inherit; text-decoration:none }
.member-link span { overflow-wrap:anywhere; min-width:0; font-weight:700 }
.entry.person { padding:24px 0 }
.person .member-link span { font-size:1.2rem }
.person .btn { font-size:1.05rem; padding:.3rem .6rem }
.entry-title { display:flex; flex-wrap:wrap; align-items:center; gap:10px; min-width:0 }
</style>
