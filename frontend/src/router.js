import { createRouter, createWebHistory } from 'vue-router'
import { sitzung } from './api'

const routes = [
  { path: '/', component: () => import('./views/Start.vue') },
  { path: '/einrichten', component: () => import('./views/Einrichten.vue'), meta: { offen: true } },
  { path: '/mangel', component: () => import('./views/Mangel.vue') },
  { path: '/kundendienst', component: () => import('./views/Kundendienst.vue') },
  { path: '/fahrzeuge', component: () => import('./views/FahrzeugListe.vue') },
  { path: '/fahrzeuge/:id', component: () => import('./views/Fahrzeugakte.vue'), props: true },
  { path: '/f/:code', component: () => import('./views/Nfc.vue'), props: true },
  { path: '/:pfad(.*)*', redirect: '/' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach(async (to) => {
  if (to.meta.offen) return true
  await sitzung.laden()
  if (!sitzung.ich) {
    sessionStorage.setItem('fp_ziel', to.fullPath)
    return '/einrichten'
  }
  return true
})

export default router
