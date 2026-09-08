import axios from 'axios'

// 基础 axios 实例：统一 baseURL、超时、拦截器
// baseURL 使用 '/api'，开发环境由 Vite 代理转发到后端（后续配置 proxy）
const request = axios.create({
  baseURL: '/api',
  timeout: 10000
})

// 请求拦截器：后续在此注入 JWT token
request.interceptors.request.use(
  (config) => {
    // const token = localStorage.getItem('token')
    // if (token) config.headers.Authorization = `Bearer ${token}`
    return config
  },
  (error) => Promise.reject(error)
)

// 响应拦截器：后续在此解包统一返回体 + 统一错误提示（ElMessage）
request.interceptors.response.use(
  (response) => response,
  (error) => Promise.reject(error)
)

// 把你配置好、装好了拦截器的 request 实例导出，供别的 vue 文件导入使用
export default request
