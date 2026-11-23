import request from './request'
import type { LoginResult, UserInfo } from '@/types'

// 用户模块接口（对应 backend-java Base Path：/api/user）

/** 登录请求参数 */
export interface LoginParams {
  username: string
  password: string
}

/** 注册请求参数（昵称必填，邮箱可选） */
export interface RegisterParams {
  username: string
  password: string
  nickname: string
  email?: string
}

/** 用户登录：返回 token + 用户信息 */
export function login(data: LoginParams): Promise<LoginResult> {
  return request.post<LoginResult>('/user/login', data)
}

/** 用户注册：返回用户信息（不含密码） */
export function register(data: RegisterParams): Promise<UserInfo> {
  return request.post<UserInfo>('/user/register', data)
}

/** 获取当前登录用户信息 */
export function getUserInfo(): Promise<UserInfo> {
  return request.get<UserInfo>('/user/info')
}
