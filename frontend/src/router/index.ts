/** 路由表：无登录守卫，全部页面直连。 */
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

const routes: RouteRecordRaw[] = [
  {
    path: '/',
    component: () => import('@/components/layout/AppLayout.vue'),
    redirect: '/dashboard',
    children: [
      { path: 'dashboard', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { title: '工作台' } },
      { path: 'files', name: 'files', component: () => import('@/views/files/FileListView.vue'), meta: { title: '文件库' } },
      { path: 'files/:id', name: 'file-detail', component: () => import('@/views/files/FileDetailView.vue'), meta: { title: '文件详情' } },
      { path: 'process', name: 'process-task', component: () => import('@/views/processing/ProcessTaskView.vue'), meta: { title: '处理任务' } },
      { path: 'cut', name: 'cut-review', component: () => import('@/views/processing/CutReviewView.vue'), meta: { title: '切分审核' } },
      { path: 'extraction', name: 'extraction-review', component: () => import('@/views/processing/ExtractionReviewView.vue'), meta: { title: '抽取审核' } },
      { path: 'graph', name: 'graph', component: () => import('@/views/graph/GraphView.vue'), meta: { title: '知识图谱' } },
      { path: 'schema', name: 'schema', component: () => import('@/views/schema/SchemaManageView.vue'), meta: { title: 'Schema 管理' } },
      { path: 'rules', name: 'rules', component: () => import('@/views/rules/RuleConfigView.vue'), meta: { title: '规则配置' } },
      { path: 'export', name: 'export', component: () => import('@/views/export/ExportView.vue'), meta: { title: '数据导出' } },
      { path: 'chat', name: 'chat', component: () => import('@/views/chat/ChatView.vue'), meta: { title: '智能问答' } },
    ],
  },
  { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 无登录守卫：页面标题
router.afterEach((to) => {
  const title = (to.meta.title as string) || ''
  document.title = title ? `${title} - SmartAsk` : 'SmartAsk 智能问答与知识图谱平台'
})

export default router
