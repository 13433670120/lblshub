import axios, { AxiosError, type AxiosRequestConfig, type AxiosResponse } from 'axios'
import { ElMessage } from 'element-plus'
import router from '@/router'
import type { Result } from '@/types'

// 统一 axios 实例：baseURL 指向 /api，开发环境由 Vite proxy 转发到 backend-java（http://localhost:8080）
const instance = axios.create({
  baseURL: '/api',
  timeout: 30000
})

// 请求拦截器：从 localStorage 读取 token，注入 Authorization 请求头
instance.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem('token')
    if (token) {
      config.headers.Authorization = `Bearer ${token}`
    }
    return config
  },
  (error) => Promise.reject(error)
)

// 响应拦截器：统一解包 Result、统一错误提示、401 自动跳登录
instance.interceptors.response.use(
  (response: AxiosResponse) => {
    const res = response.data as Result<unknown>
    // 后端统一返回体：code === 200 表示成功，直接解包出 data 返回给调用方
    // axios 拦截器类型上固定返回 AxiosResponse，这里运行时实际返回的是解包后的 data，
    // 故做一次局部类型断言；对外真实返回类型由下方 HttpClient 接口保证
    if (res && res.code === 200) {
      return res.data as unknown as AxiosResponse
    }
    // HTTP 200 但业务失败（400 参数错误 / 403 越权 / 404 / 500 等）
    ElMessage.error(res?.message || '操作失败')
    return Promise.reject(new Error(res?.message || '操作失败'))
  },
  (error: AxiosError<{ code?: number; message?: string }>) => {
    const status = error.response?.status
    const message = error.response?.data?.message
    if (status === 401) {
      // 登录失效：清除本地登录态并跳回登录页（走 router 跳转，自动适配部署 base）
      localStorage.removeItem('token')
      localStorage.removeItem('userInfo')
      ElMessage.error('登录已过期，请重新登录')
      if (router.currentRoute.value.path !== '/login') {
        router.replace('/login')
      }
    } else {
      ElMessage.error(message || '网络异常，请稍后重试')
    }
    return Promise.reject(error)
  }
)

// 「已解包」的请求客户端类型：响应拦截器运行时返回的是 Result.data，
// 这里用泛型把真实返回类型暴露给调用方，避免各 api 模块重复做类型断言
export interface HttpClient {
  get<T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T>
  post<T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  put<T = unknown>(url: string, data?: unknown, config?: AxiosRequestConfig): Promise<T>
  delete<T = unknown>(url: string, config?: AxiosRequestConfig): Promise<T>
}

// AxiosInstance 的请求方法签名返回 AxiosResponse，与拦截器解包后的 data 类型不一致；
// 此处整体收窄为 HttpClient，使调用方 request.get<T>() 直接拿到 Promise<T>，无需逐个断言
const request = instance as unknown as HttpClient

export default request
