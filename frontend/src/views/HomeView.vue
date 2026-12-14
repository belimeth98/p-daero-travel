<script setup>
import { onMounted, ref } from 'vue'
import { boards, posts } from '../api/community'
import { RouterLink, useRouter } from 'vue-router'
import AppIcon from '../components/AppIcon.vue'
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
const featured = [
  {
    name: '제주',
    country: 'KR',
    text: '자연과 함께하는 여행',
    icon: 'mountain',
  },
  { name: '부산', country: 'KR', text: '바다와 도시가 만나는 곳', icon: 'pin' },
  {
    name: '도쿄',
    country: 'JP',
    text: '가깝고 특별한 해외여행',
    icon: 'plane',
  },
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
  <div class="shell home-page">
    <p v-if="accountDeactivated" class="notice-panel mt-3 mb-0" role="status">회원 탈퇴가 완료됐어요.</p>
    <section class="home-hero">
      <span class="hero-label">TRAVEL YOUR WAY</span>
      <h1>
        P들을 위한 여행가이드<span class="heading-sparks" aria-hidden="true"
          >✦</span
        >
      </h1>
      <p>계획이 없어도 괜찮아. 원하는 대로, P대로!</p>
    </section>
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
          <AppIcon name="plane" />해외여행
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
      <button class="btn btn-secondary search-submit">검색</button>
    </form>
    <section class="quick-grid" aria-label="빠른 여행 메뉴">
      <RouterLink to="/transport" class="quick-tile secondary-tint"
        ><AppIcon name="train" :size="43" />
        <div>
          <h2>교통편 검색</h2>
          <p>기차, 버스, 시외버스, 국내항공</p>
        </div>
        <AppIcon name="chevron" /></RouterLink
      ><RouterLink to="/destinations" class="quick-tile accent-tint"
        ><AppIcon name="pin" :size="43" />
        <div>
          <h2>관광지 탐색</h2>
          <p>지역별 관광지 확인</p>
        </div>
        <AppIcon name="chevron" /></RouterLink
      ><RouterLink to="/recommendations" class="quick-tile secondary-tint"
        ><AppIcon name="compass" :size="43" />
        <div>
          <h2>맞춤 추천</h2>
          <p>내 취향에 맞는 관광지</p>
        </div>
        <AppIcon name="chevron" /></RouterLink
      ><RouterLink to="/trips/new" class="quick-tile accent-tint"
        ><AppIcon name="calendar" :size="43" />
        <div>
          <h2>여행 만들기</h2>
          <p>나만의 여행 계획 시작하기</p>
        </div>
        <AppIcon name="chevron"
      /></RouterLink>
    </section>
    <div class="home-lower">
      <section>
        <div class="section-heading">
          <h2>추천 여행지</h2>
          <RouterLink to="/destinations"
            >더보기 <AppIcon name="chevron" :size="17"
          /></RouterLink>
        </div>
        <div class="city-card-grid">
          <RouterLink
            v-for="item in featured"
            :key="item.name"
            :to="{
              path: '/destinations',
              query: { country_code: item.country, search: item.name },
            }"
            class="city-card"
            ><div class="city-art">
              <AppIcon :name="item.icon" :size="44" />
            </div>
            <div class="city-card-body">
              <h3>{{ item.name }}</h3>
              <p>{{ item.text }}</p>
            </div></RouterLink
          >
        </div>
      </section>
      <section>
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
    </div>
    <section class="home-banner">
      <AppIcon name="compass" :size="46" />
      <h2>지금, 나만의 여행을 시작해보세요!</h2>
      <RouterLink to="/trips/new" class="btn btn-primary"
        >여행 만들기 <AppIcon name="chevron"
      /></RouterLink>
    </section>
  </div>
</template>
<style scoped>
.story-link{display:grid;grid-template-columns:auto minmax(0,1fr) auto;align-items:center;gap:12px;padding:17px 0;text-decoration:none;color:var(--ink)}
.story-link + .story-link{border-top:1px solid var(--line)}
.story-link:hover strong{text-decoration:underline}
</style>
