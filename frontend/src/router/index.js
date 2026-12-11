import { createRouter, createWebHistory } from 'vue-router'
import HomeView from '../views/HomeView.vue'
import DestinationListView from '../views/DestinationListView.vue'
import DestinationDetailView from '../views/DestinationDetailView.vue'
import SignupView from '../views/SignupView.vue'
import LoginView from '../views/LoginView.vue'
import MyProfileView from '../views/MyProfileView.vue'

export default createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'home', component: HomeView },
    { path: '/destinations', name: 'destinations', component: DestinationListView, props: { mode: 'browse' } },
    { path: '/destinations/:id(\\d+)', name: 'destination-detail', component: DestinationDetailView },
    { path: '/favorites', name: 'favorites', component: DestinationListView, props: { mode: 'favorites' } },
    { path: '/recommendations', name: 'recommendations', component: DestinationListView, props: { mode: 'recommendations' } },
    { path: '/signup', name: 'signup', component: SignupView },
    { path: '/login', name: 'login', component: LoginView },
    { path: '/mypage', name: 'profile', component: MyProfileView },
  ],
})
