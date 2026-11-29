import { createRouter, createWebHistory } from 'vue-router'

import CollectionHandoverView from '@/views/CollectionHandoverView.vue'
import CollectionWorkbenchView from '@/views/CollectionWorkbenchView.vue'
import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 固定路径要排在 /:moduleKey 之前，避免被当成模块 key。
    { path: '/collection-handover', name: 'collection-handover', component: CollectionHandoverView },
    { path: '/collection-workbench', name: 'collection-workbench', component: CollectionWorkbenchView },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
