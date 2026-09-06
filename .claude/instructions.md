# 项目开发约束（必须遵守）
整体架构：Java SpringBoot3业务服务 + Python FastAPI AI微服务 + Vue3+TS前端。
1. 业务CRUD、鉴权、用户管理全部写在 backend‑java，SpringBoot只通过WebClient HTTP调用Python AI服务，Java不直接操作向量库、不写RAG逻辑。
2. RAG、文档解析、Embedding、LLM调用、ChromaDB向量库全部在 ai‑python‑service FastAPI项目，提供REST接口。
3. 前端代码全部位于 frontend‑vue3，Vue3+TypeScript+Element‑Plus。
4. 禁止将Python代码写入Java项目目录，禁止Java内部实现大模型RAG。
5. 所有敏感信息：数据库密码、LLM API密钥存放在.env / application‑dev.yml，禁止硬编码密钥，密钥文件禁止提交git。
6. 每次修改代码，尽量给出简短说明；生成接口同时输出请求响应示例。
7. Python侧使用conda环境 ai‑service(python3.11)，新增依赖写入requirements.txt。
8. Java侧使用maven管理依赖；前端使用package.json管理依赖。
9. 数据库：PostgreSQL业务库；向量库ChromaDB归Python服务管理。
10. 做任务优先最小可用实现，不要一次性堆砌全部功能，迭代开发。
