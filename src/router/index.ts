import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'
import PortalLayout from '@/layouts/PortalLayout.vue'
import StaffLayout from '@/layouts/StaffLayout.vue'

const routes: RouteRecordRaw[] = [
  { path: '/', redirect: '/portal/chat' },
  {
    path: '/portal',
    component: PortalLayout,
    redirect: '/portal/chat',
    children: [
      {
        path: 'chat',
        name: 'portal-chat',
        component: () => import('@/views/portal/ChatView.vue'),
        meta: { title: '在线售后', portalFixed: true },
      },
      {
        path: 'orders',
        name: 'portal-orders',
        component: () => import('@/views/portal/OrdersView.vue'),
        meta: { title: '我的订单' },
      },
      {
        path: 'tickets',
        name: 'portal-tickets',
        component: () => import('@/views/portal/TicketsView.vue'),
        meta: { title: '我的工单' },
      },
    ],
  },
  {
    path: '/workbench',
    component: StaffLayout,
    children: [
      {
        path: '',
        name: 'workbench',
        component: () => import('@/views/staff/WorkbenchView.vue'),
        meta: { title: '会话工作台', fill: true },
      },
    ],
  },
  {
    path: '/admin',
    component: StaffLayout,
    children: [
      {
        path: '',
        name: 'admin-dashboard',
        component: () => import('@/views/staff/DashboardView.vue'),
        meta: { title: '数据看板' },
      },
    ],
  },
  {
    path: '/admin/knowledge',
    component: StaffLayout,
    children: [
      {
        path: '',
        name: 'admin-knowledge',
        component: () => import('@/views/staff/KnowledgeView.vue'),
        meta: { title: '知识库' },
      },
    ],
  },
  {
    path: '/admin/rules',
    component: StaffLayout,
    children: [
      {
        path: '',
        name: 'admin-rules',
        component: () => import('@/views/staff/RulesView.vue'),
        meta: { title: '售后规则' },
      },
    ],
  },
  {
    path: '/admin/audit',
    component: StaffLayout,
    children: [
      {
        path: '',
        name: 'admin-audit',
        component: () => import('@/views/staff/AuditView.vue'),
        meta: { title: '工具审计' },
      },
    ],
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('@/views/NotFoundView.vue'),
    meta: { title: '页面不存在' },
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior(_to, _from, savedPosition) {
    return savedPosition ?? { top: 0 }
  },
})

export default router
