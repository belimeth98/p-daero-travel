import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import DestinationListView from '../views/DestinationListView.vue'
import DestinationDetailView from '../views/DestinationDetailView.vue'
import SignupView from '../views/SignupView.vue'
import LoginView from '../views/LoginView.vue'
import MyProfileView from '../views/MyProfileView.vue'

import TripListView from '../views/TripListView.vue'
import TripCreateView from '../views/TripCreateView.vue'
import TripDetailView from '../views/TripDetailView.vue'
import ExpenseView from '../views/ExpenseView.vue'
import CommunityView from '../views/CommunityView.vue'
import PostDetailView from '../views/PostDetailView.vue'
import PostEditorView from '../views/PostEditorView.vue'
import TransportSearchView from '../views/TransportSearchView.vue'
import AssistantView from '../views/AssistantView.vue'

export default createRouter({
  history: createWebHistory(),
  scrollBehavior(to) {
    if (!to.hash) return { top: 0 }

    const el = document.getElementById(to.hash.slice(1))
    return el ? { el } : false
  },
  routes: [
    { path: '/trips', name: 'trips', component: TripListView },
    { path: '/trips/new', name: 'trip-create', component: TripCreateView },
    {
      path: '/trips/:id(\\d+)/edit',
      name: 'trip-edit',
      component: TripCreateView,
    },
    {
      path: '/trips/:id(\\d+)',
      name: 'trip-detail',
      component: TripDetailView,
    },
    {
      path: '/trips/:id(\\d+)/expenses',
      name: 'expenses',
      component: ExpenseView,
    },
    {
      path: '/community',
      name: 'community',
      component: CommunityView,
    },
    { path: '/community/new', name: 'post-create', component: PostEditorView },
    { path: '/community/:id(\\d+)', name: 'post-detail', component: PostDetailView },
    { path: '/community/:id(\\d+)/edit', name: 'post-edit', component: PostEditorView },
    {
      path: '/transport',
      name: 'transport',
      component: TransportSearchView,
    },
    { path: '/assistant', name: 'assistant', component: AssistantView },
    { path: '/', name: 'home', component: HomeView },
    {
      path: '/destinations',
      name: 'destinations',
      component: DestinationListView,
      props: { mode: 'browse' },
    },
    {
      path: '/destinations/:id(\\d+)',
      name: 'destination-detail',
      component: DestinationDetailView,
    },
    {
      path: '/favorites',
      name: 'favorites',
      component: DestinationListView,
      props: { mode: 'favorites' },
    },
    {
      path: '/recommendations',
      name: 'recommendations',
      component: DestinationListView,
      props: { mode: 'recommendations' },
    },
    { path: '/signup', name: 'signup', component: SignupView },
    { path: '/login', name: 'login', component: LoginView },
    {
      path: '/mypage',
      alias: '/profile',
      name: 'profile',
      component: MyProfileView,
    },
  ],
})
