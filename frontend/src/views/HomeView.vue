<script setup>
import { onMounted, ref } from 'vue'
import { boards, posts } from '../api/community'
import { RouterLink, useRouter } from 'vue-router'
import busanImage from '../assets/featured-destinations/busan.webp'
import gangneungImage from '../assets/featured-destinations/gangneung.webp'
import jejuImage from '../assets/featured-destinations/jeju.webp'
import tokyoImage from '../assets/featured-destinations/tokyo.webp'
import AppIcon from '../components/AppIcon.vue'
import BetaBadge from '../components/BetaBadge.vue'
import HomeCta from '../components/scenes/HomeCta.vue'
import HomeHeroScene from '../components/scenes/HomeHeroScene.vue'
import RoadStory from '../components/scenes/RoadStory.vue'
const router = useRouter(),
  scope = ref('domestic'),
  country = ref('JP'),
  search = ref('')
const accountDeactivated = router.options.history.state.accountDeactivated === true
const recent = ref([])
const boardMessage = ref('여행 이야기를 불러오고 있어요.')
onMounted(async () => {
  try {
    recent.value = (await posts({page_size:3})).data.results
    boardMessage.value = '첫 여행 이야기를 들려주세요.'
  } catch {
    boardMessage.value = '지금은 최신 글을 불러올 수 없어요.'
  }
})
const quickMenu = [
  { to: '/transport', icon: 'train', title: '교통편 검색', text: '카카오맵·Google Maps에서 이동 경로 확인', tint: 'blue' },
  { to: '/destinations', icon: 'pin', title: '관광지 탐색', text: '지역별 관광지 확인', tint: 'green' },
  { to: '/recommendations', icon: 'compass', title: '맞춤 추천', text: '내 취향에 맞는 관광지', tint: 'blue' },
  { to: '/trips/new', icon: 'calendar', title: '여행 만들기', text: '나만의 여행 계획 시작하기', tint: 'green' },
]
const featured = [
  { name: '제주', country: 'KR', text: '자연과 함께하는 여행', region: '국내', tag: '#자연', image: jejuImage },
  { name: '부산', country: 'KR', text: '바다와 도시가 만나는 곳', region: '국내', tag: '#바다', image: busanImage },
  { name: '강릉', country: 'KR', text: '커피 향 따라 걷는 해변', region: '국내', tag: '#산책', image: gangneungImage },
  { name: '도쿄', country: 'JP', text: '가깝고 특별한 해외여행', region: '해외 · 일본', tag: '#도시', image: tokyoImage },
]
function find() {
  router.push({
    path: '/destinations',
    query: {
      country_code: scope.value === 'domestic' ? 'KR' : country.value,
      search: search.value.trim(),
    },
  })
}
</script>
<template>
  <div class="home">
    <p v-if="accountDeactivated" class="shell notice-panel mt-3 mb-0" role="status">회원 탈퇴가 완료됐어요.</p>
    <section class="hero">
      <div class="hero-copy">
        <span class="hero-badge">TRAVEL YOUR WAY</span>
        <h1>계획이 없어도, 일단 출발</h1>
        <p>P들을 위한 여행가이드 · 원하는 대로, P대로!</p>
      </div>
      <HomeHeroScene />
    </section>
    <div class="shell search-wrap">
      <form class="home-search" @submit.prevent="find">
      <div class="travel-switch" role="group" aria-label="여행 구분">
        <button
          type="button"
          :class="{ selected: scope === 'domestic' }"
          :aria-pressed="scope === 'domestic'"
          @click="scope = 'domestic'"
        >
          <AppIcon name="pin" />국내여행</button
        ><button
          type="button"
          :class="{ selected: scope === 'overseas' }"
          :aria-pressed="scope === 'overseas'"
          @click="scope = 'overseas'"
        >
          <AppIcon name="plane" />해외여행<BetaBadge />
        </button>
      </div>
      <select
        v-if="scope === 'overseas'"
        v-model="country"
        class="form-select overseas-country"
        aria-label="해외 국가"
      >
        <option value="JP">일본</option>
        <option value="US">미국</option>
        <option value="AU">호주</option>
        <option value="IT">이탈리아</option>
        <option value="CH">스위스</option>
        <option value="SG">싱가포르</option>
        <option value="TW">대만</option>
        <option value="VN">베트남</option>
      </select>
      <div class="search-field">
        <AppIcon name="search" /><input
          v-model="search"
          maxlength="200"
          placeholder="어디로 떠나시나요? (지역, 관광지, 키워드)"
          aria-label="여행지 검색"
        />
      </div>
      <button class="btn btn-secondary search-submit">출발하기</button>
    </form>
    </div>
    <section class="home-section quick" aria-label="빠른 여행 메뉴">
      <RouterLink v-for="item in quickMenu" :key="item.to" :to="item.to" class="quick-card">
        <span class="quick-badge" :class="item.tint"><AppIcon :name="item.icon" :size="42" /></span>
        <h2>{{ item.title }}</h2>
        <p>{{ item.text }}</p>
      </RouterLink>
    </section>
    <section class="home-section road">
      <h2>P의 여행은 이렇게 굴러가요</h2>
      <p>길 위의 차를 따라 네 정거장을 지나면 여행 준비가 끝나요</p>
      <RoadStory />
    </section>
    <section class="home-section">
      <div class="section-heading">
        <h2>추천 여행지</h2>
        <RouterLink to="/destinations">더보기 <AppIcon name="chevron" :size="17" /></RouterLink>
      </div>
      <div class="cities">
        <RouterLink v-for="item in featured" :key="item.name" class="city"
          :to="{ path: '/destinations', query: { country_code: item.country, search: item.name } }">
          <img class="city-image" :src="item.image" alt="" width="900" height="600" loading="lazy" decoding="async" />
          <div class="city-text">
            <h3>{{ item.name }}</h3>
            <p>{{ item.text }}</p>
          </div>
          <div class="city-meta"><strong>{{ item.region }}<BetaBadge v-if="item.country !== 'KR'" /></strong><span>{{ item.tag }}</span></div>
        </RouterLink>
      </div>
    </section>
    <section class="home-section">
        <div class="section-heading">
          <h2>다른 여행자들의 이야기</h2>
          <RouterLink to="/community"
            >더보기 <AppIcon name="chevron" :size="17"
          /></RouterLink>
        </div>
        <div v-if="recent.length" class="panel">
          <RouterLink v-for="item in recent" :key="item.id" :to="'/community/'+item.id" class="story-link">
            <span class="status-tag">{{boards[item.board_type]}}</span>
            <strong class="text-truncate">{{item.title}}</strong>
            <AppIcon name="chevron" :size="18"/>
          </RouterLink>
        </div>
        <div v-else class="course-empty">
          <span class="icon-tile accent-tint"
            ><AppIcon name="route" :size="35"
          /></span>
          <div>
            <p role="status">{{boardMessage}}</p>
            <RouterLink to="/community" class="text-link"
              >커뮤니티 보기 →</RouterLink
            >
          </div>
        </div>
      </section>
    <HomeCta />
  </div>
</template>
<style scoped>
.hero { position: relative; display: flex; flex-direction: column; background: var(--secondary-tint); overflow: hidden; }
.hero-copy { position: relative; z-index: 1; display: flex; flex-direction: column; align-items: center; gap: 14px; padding: 48px 24px 0; text-align: center; pointer-events: none; }
.hero-badge { background: var(--accent); border-radius: 999px; padding: 7px 18px; font-size: 13px; font-weight: 700; letter-spacing: .12em; }
.hero h1 { margin: 0; font-size: clamp(34px, 5.4vw, 68px); word-break: keep-all; }
.hero p { margin: 0; font-size: 18px; color: var(--muted); word-break: keep-all; }
/* 화면이 넓을수록 그림이 커지므로 높이도 함께 늘려 뒤의 산이 잘리지 않게 한다. */
.hero :deep(.pd-hero-art) { display: block; width: 100%; height: clamp(360px, 23vw, 600px); overflow: visible; }
.search-wrap { position: relative; margin-top: 28px; max-width: 1180px; }
.search-wrap .home-search { margin: 0; border: 0; border-radius: 999px; box-shadow: 0 16px 40px rgb(38 49 58 / 16%); }
.search-wrap .home-search { background: #fff; padding: 12px; gap: 14px; }
.search-wrap .travel-switch { gap: 8px; }
.search-wrap .travel-switch button, .search-wrap .search-field, .search-wrap .overseas-country { border-radius: 999px; }
.search-wrap .search-field { border-color: transparent; }
.search-wrap .search-submit { border-radius: 999px; background: var(--road); border-color: var(--road); color: #fff; font-weight: 700; }
.home-section { max-width: 1160px; margin: 0 auto; padding: 64px 24px 0; }
.quick { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 18px; padding-top: 48px; }
.quick-card, .city { border: 1px solid var(--line); background: #fff; color: var(--ink); text-decoration: none; transition: transform .35s cubic-bezier(.2,.8,.2,1), box-shadow .35s; }
.quick-card:hover, .city:hover { transform: translateY(-8px); box-shadow: 0 18px 34px rgb(38 49 58 / 14%); }
.quick-card { display: flex; flex-direction: column; align-items: center; gap: 10px; border-radius: 14px; padding: 30px 20px; text-align: center; }
.quick-card h2 { margin: 0; font-size: 23px; }
.quick-card p { margin: 0; font-size: 14px; color: var(--muted); }
.quick-badge { width: 84px; height: 84px; border-radius: 50%; display: flex; align-items: center; justify-content: center; color: var(--road); }
.quick-badge.blue { background: var(--secondary-tint); }
.quick-badge.green { background: var(--accent); }
.road { text-align: center; padding-top: 96px; }
.road > p { color: var(--muted); margin: 0; }
.road :deep(.pd-road-art) { width: 100%; height: auto; margin-top: 12px; }
.cities { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 20px; }
.city { display: block; border-radius: 10px; overflow: hidden; }
.city-image { display: block; width: 100%; height: auto; }
.city-text { padding: 14px 16px 0; }
.city-text h3 { margin: 0 0 6px; font-size: 19px; }
.city-text p { margin: 0; font-size: 13px; color: var(--muted); }
.city-meta { display: flex; justify-content: space-between; gap: 8px; margin-top: 14px; border-top: 1px solid var(--line); padding: 12px 16px; font-size: 13px; }
.story-link{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:12px;padding:17px 0;text-decoration:none;color:var(--ink)}
.story-link + .story-link{border-top:1px solid var(--line)}
.story-link:hover strong{text-decoration:underline}
@media (max-width: 960px) {
  .quick, .cities { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .search-wrap .home-search { border-radius: 24px; }
  .search-wrap .search-field { border-color: var(--line); }
}
@media (max-width: 600px) {
  .hero-copy { padding-top: 32px; }
  .hero :deep(.pd-hero-art) { height: 280px; }
  .home-section { padding-left: 16px; padding-right: 16px; }
}
@media (prefers-reduced-motion: reduce) {
  .quick-card, .city { transition: none; }
}
</style>
