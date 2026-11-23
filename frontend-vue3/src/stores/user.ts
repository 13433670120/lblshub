import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { login as loginApi, register as registerApi, type LoginParams, type RegisterParams } from '@/api/user'
import type { UserInfo } from '@/types'

// 登录态存储 key：token 持久化，刷新页面不丢登录态
const TOKEN_KEY = 'token'
const USER_KEY = 'userInfo'

/** 从 localStorage 读取缓存的用户信息（JSON 解析失败则返回 null） */
function readCachedUser(): UserInfo | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as UserInfo
  } catch {
    return null
  }
}

/** 用户 store：token + 用户信息 + 登录/注册/登出 action */
export const useUserStore = defineStore('user', () => {
  // 初始化时直接从 localStorage 恢复，保证刷新后顶栏昵称等信息不丢失
  const token = ref<string>(localStorage.getItem(TOKEN_KEY) || '')
  const userInfo = ref<UserInfo | null>(readCachedUser())

  const isLoggedIn = computed(() => !!token.value)

  /** 登录：写入 token 与用户信息，并持久化到 localStorage */
  async function login(params: LoginParams) {
    const data = await loginApi(params)
    token.value = data.token
    userInfo.value = data.user
    localStorage.setItem(TOKEN_KEY, data.token)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
  }

  /** 注册：只调后端接口，不自动登录（注册成功后由用户手动切到登录页） */
  async function register(params: RegisterParams) {
    await registerApi(params)
  }

  /** 登出：清空内存状态与 localStorage */
  function logout() {
    token.value = ''
    userInfo.value = null
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  return { token, userInfo, isLoggedIn, login, register, logout }
})
