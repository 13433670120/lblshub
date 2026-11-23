// 前端全局共享类型定义
// 与 backend-java 的 Result<T> / 各 VO 结构一一对应，字段名保持一致

/** 后端统一返回体 Result<T>（HTTP 200 时响应拦截器会解包出其中的 data；删除等接口 data 为 null，故标记可空） */
export interface Result<T = unknown> {
  code: number
  message: string
  data: T | null
}

/** 用户信息（注册 / 登录 / 获取当前用户 共用结构，不含密码） */
export interface UserInfo {
  id: number
  username: string
  nickname: string
  email: string | null
  role: string
  createTime: string
}

/** 登录成功返回：JWT token + 用户信息 */
export interface LoginResult {
  token: string
  user: UserInfo
}

/** 分页返回体 PageResult<T> */
export interface PageResult<T> {
  records: T[]
  total: number
  pageNum: number
  pageSize: number
  pages: number
}
