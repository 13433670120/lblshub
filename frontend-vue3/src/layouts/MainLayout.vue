<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessageBox } from 'element-plus'
import {
  Document,
  Collection,
  Folder,
  ChatDotRound,
  MagicStick,
  SwitchButton
} from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

// 侧边栏菜单配置：路径、名称、图标
const menus = [
  { path: '/logs', title: '开发日志', icon: Document },
  { path: '/tags', title: '标签管理', icon: Collection },
  { path: '/knowledge', title: '知识库', icon: Folder },
  { path: '/ai-chat', title: 'AI 对话', icon: ChatDotRound },
  { path: '/ai-tools', title: 'AI 工具', icon: MagicStick }
]

// 当前激活菜单 = 当前路由路径
const activeMenu = computed(() => route.path)

// 顶栏展示的昵称：优先昵称，回退用户名
const displayName = computed(
  () => userStore.userInfo?.nickname || userStore.userInfo?.username || '未登录'
)

/** 退出登录：二次确认后清空登录态并跳回登录页 */
async function handleLogout() {
  try {
    await ElMessageBox.confirm('确定要退出登录吗？', '提示', {
      confirmButtonText: '退出',
      cancelButtonText: '取消',
      type: 'warning'
    })
  } catch {
    return // 用户取消
  }
  userStore.logout()
  router.push('/login')
}
</script>

<template>
  <el-container class="layout">
    <!-- 左侧导航 -->
    <el-aside width="220px" class="aside">
      <div class="logo">个人工作日志与文档管理平台</div>
      <el-menu :default-active="activeMenu" router class="menu" background-color="#001529" text-color="#bfcbd9" active-text-color="#409eff">
        <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
          <el-icon><component :is="item.icon" /></el-icon>
          <span>{{ item.title }}</span>
        </el-menu-item>
      </el-menu>
    </el-aside>

    <el-container>
      <!-- 顶栏：用户信息 + 退出 -->
      <el-header class="header">
        <div class="header-left" />
        <div class="header-right">
          <span class="nickname">{{ displayName }}</span>
          <el-button link type="primary" :icon="SwitchButton" @click="handleLogout">退出登录</el-button>
        </div>
      </el-header>

      <!-- 内容区：子路由渲染 -->
      <el-main class="main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<style scoped>
.layout {
  height: 100vh;
}
.aside {
  background-color: #001529;
}
.logo {
  height: 60px;
  line-height: 60px;
  text-align: center;
  color: #fff;
  font-size: 16px;
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
}
.menu {
  border-right: none;
}
.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  border-bottom: 1px solid #e6e6e6;
  background-color: #fff;
}
.header-right {
  display: flex;
  align-items: center;
  gap: 12px;
}
.nickname {
  font-size: 14px;
  color: #333;
}
.main {
  background-color: #f5f7fa;
}
</style>
