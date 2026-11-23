import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

// 路由表：登录页 + 主布局（嵌套子路由，侧边栏菜单对应日志/标签/知识库/AI 对话/AI 工具）
// 业务页面在阶段五第 2~5 轮逐步实现，当前为占位组件，保证路由与导航先跑通
const routes: RouteRecordRaw[] = [
  {
    path: '/login',
    name: 'Login',
    component: () => import('@/views/Login.vue'),
    meta: { title: '登录' }
  },
  {
    path: '/',
    component: () => import('@/layouts/MainLayout.vue'),
    redirect: '/logs',
    children: [
      {
        path: 'logs',
        name: 'Logs',
        component: () => import('@/views/log/LogList.vue'),
        meta: { title: '开发日志' }
      },
      {
        path: 'tags',
        name: 'Tags',
        component: () => import('@/views/tag/TagList.vue'),
        meta: { title: '标签管理' }
      },
      {
        path: 'knowledge',
        name: 'Knowledge',
        component: () => import('@/views/knowledge/KnowledgeList.vue'),
        meta: { title: '知识库' }
      },
      {
        path: 'ai-chat',
        name: 'AiChat',
        component: () => import('@/views/ai/AiChat.vue'),
        meta: { title: 'AI 对话' }
      },
      {
        path: 'ai-tools',
        name: 'AiTools',
        component: () => import('@/views/ai/AiTools.vue'),
        meta: { title: 'AI 工具' }
      }
    ]
  },
  // 未匹配路由统一重定向到日志首页
  { path: '/:pathMatch(.*)*', redirect: '/logs' }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

// 路由守卫：未登录跳登录页（记住来源，登录后可回跳），已登录访问登录页则回主布局
router.beforeEach((to) => {
  const token = localStorage.getItem('token')
  if (!token && to.path !== '/login') {
    return { path: '/login', query: { redirect: to.fullPath } }
  }
  if (token && to.path === '/login') {
    return { path: '/' }
  }
  return true
})

export default router
