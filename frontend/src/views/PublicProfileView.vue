<script setup>
import AppIcon from '../components/AppIcon.vue'
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, initializeCsrf } from '../api/client'
import { categoryLabel, dateLabel, issue } from '../api/community'
import { useAuthStore } from '../stores/auth'
import ApiNotice from '../components/ApiNotice.vue'
import MemberAvatar from '../components/MemberAvatar.vue'
import defaultAvatar from '../assets/default-avatar.webp'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const tabs = { posts: '공개 글', courses: '공유 코스', followers: '팔로워', following: '팔로잉' }
const tab = computed(() => Object.hasOwn(tabs, route.query.tab) ? route.query.tab : 'posts')
const people = computed(() => ['followers','following'].includes(tab.value))
const page = computed(() => Math.max(1, parseInt(route.query.page) || 1))
const member = ref(null)
const data = ref(null)
const loading = ref(false)
const busy = ref(false)
const error = ref('')
const avatarFailed = ref(false)
const avatarSrc = computed(() => avatarFailed.value ? null : member.value?.avatar_url)
let version = 0

function select(name, number = 1) {
  router.push({ path: route.path, query: {tab:name, page:number} })
}
async function load() {
  const ticket = ++version
  const user = route.params.id
  loading.value = true
  error.value = ''
  member.value = data.value = null
  try {
    const profile = await api.get('users/' + user + '/')
    if (ticket !== version) return
    member.value = profile.data
    avatarFailed.value = false
    if (people.value && !auth.account) return
    const root = people.value ? 'users/' + user + '/' : ''
    const params = {page:page.value, page_size:10}
    if (!people.value) params.author_id = user
    const result = await api.get(root + tab.value + '/', { params })
    if (ticket === version) data.value = result.data
  } catch (e) {
    if (ticket === version) error.value = e.response?.status === 404 ? '공개 정보를 찾을 수 없어요.' : issue(e)
  } finally {
    if (ticket === version) loading.value = false
  }
}
watch([() => route.fullPath, () => auth.account?.id], load, {immediate:true})
async function follow(user) {
  const ticket = version
  busy.value = true
  try {
    await initializeCsrf()
    if (ticket !== version) return
    await api.request({method:user.following ? 'delete' : 'put', url:'users/' + user.id + '/follow/'})
    if (ticket !== version) return
    if (member.value.is_self && tab.value === 'following' && user.following && data.value.results.length === 1 && page.value > 1) {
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
  <section class="shell public-page py-4">
    <RouterLink to="/community" class="text-link">← 커뮤니티</RouterLink>
    <ApiNotice :error="error" :loading="loading" @retry="load"/>
    <template v-if="member && !loading">
      <header class="panel identity mt-4">
        <img v-if="avatarSrc" class="initial avatar" :src="avatarSrc" alt="" @error="avatarFailed = true" />
        <img v-else class="initial avatar" :src="defaultAvatar" alt="" />
        <div>
          <h1>{{ member.nickname }}</h1>
          <p class="mb-0 text-secondary">팔로워 {{ member.follower_count }}명 · 팔로잉 {{ member.following_count }}명</p>
        </div>
        <RouterLink v-if="member.is_self" class="btn btn-outline-secondary" to="/mypage">내 정보 관리</RouterLink>
        <button v-else-if="auth.account" class="btn" :class="member.following ? 'btn-outline-secondary' : 'btn-primary'"
          :disabled="busy" @click="follow(member)">{{ member.following ? '팔로우 취소' : '팔로우' }}</button>
        <RouterLink v-else :to="{name:'login', query:{next:route.path}}" class="btn btn-primary">로그인하고 팔로우</RouterLink>
      </header>
      <nav class="profile-tabs" aria-label="프로필 메뉴">
        <button v-for="(name, key) in tabs" :key="key" class="btn" :class="{ 'btn-primary':key === tab }"
          :aria-pressed="key === tab" @click="select(key)">{{ name }}
          {{ member[{posts:'post_count',courses:'course_count',followers:'follower_count',following:'following_count'}[key]] }}
        </button>
      </nav>
      <div v-if="data" class="panel">
        <p v-if="!data.count" class="text-center text-secondary my-4">
          {{ people ? '목록에 표시할 여행자가 없어요.' : '아직 공개된 내용이 없어요.' }}
        </p>
        <template v-if="people">
          <div class="entry person" v-for="user in data.results" :key="user.id">
            <RouterLink :to="'/users/' + user.id" class="member-link"><MemberAvatar :src="user.avatar_url" :size="58" /><span>{{ user.nickname }}</span></RouterLink>
            <button v-if="auth.account && user.id !== auth.account.id" class="btn btn-outline-secondary btn-sm"
              :disabled="busy" @click="follow(user)">{{ user.following ? '팔로우 취소' : '팔로우' }}</button>
          </div>
        </template>
        <template v-else>
          <RouterLink class="entry" v-for="row in data.results" :key="row.id"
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
          <button class="btn btn-outline-secondary" :disabled="!data.previous" @click="select(tab,page-1)">이전</button>
          {{ page }} / {{ Math.ceil(data.count / 10) }}
          <button class="btn btn-outline-secondary" :disabled="!data.next" @click="select(tab,page+1)">다음</button>
        </nav>
      </div>
      <RouterLink v-else-if="people && !auth.account" :to="{ name:'login',query:{next:route.path,tab} }">로그인하고 목록 보기</RouterLink>
    </template>
  </section>
</template>
<style scoped>
.public-page { max-width:970px; overflow-wrap:anywhere }
.identity,.profile-tabs,.entry { display:flex; flex-wrap:wrap; align-items:center; gap:16px }
.identity h1 { font-size:clamp(24px,4vw,34px); margin-bottom:5px }
.identity .btn { margin-left:auto }
.initial.avatar { object-fit:cover }
.initial { width:70px; height:70px; border-radius:50% }
.profile-tabs { margin:28px 0 18px; gap:6px; border-bottom:1px solid var(--line) }
.profile-tabs .btn { border-radius:12px 12px 0 0 }
.entry { padding:18px 0; justify-content:space-between; color:var(--ink); text-decoration:none }
.entry + .entry { border-top:1px solid var(--line) }
.entry:hover strong { text-decoration:underline }
.entry small { color:var(--muted) }
@media(max-width:560px){.profile-tabs .btn { font-size:14px; padding:9px 6px } .identity .btn { width:100% }}
.member-link { display:flex; align-items:center; gap:22px; min-width:0; color:inherit; text-decoration:none }
.member-link span { overflow-wrap:anywhere; min-width:0; font-weight:700 }
.entry.person { padding:24px 0 }
.person .member-link span { font-size:1.2rem }
.person .btn { font-size:1.05rem; padding:.3rem .6rem }
.entry-title { display:flex; flex-wrap:wrap; align-items:center; gap:10px; min-width:0 }
</style>
