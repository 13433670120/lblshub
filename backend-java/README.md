# backend-java · 业务后端服务

个人工作日志与文档管理平台的 **Java 业务主服务**。只负责业务 CRUD、用户鉴权、文件管理、跨服务调用，**不实现任何 RAG / 向量检索 / LLM 逻辑**（这些统一由 `ai-python-service` 提供，Java 仅通过 WebClient HTTP 调用）。

## 技术栈

SpringBoot 3.4 · JDK 17 · SpringSecurity + JWT · MyBatis-Plus · PostgreSQL · WebClient(WebFlux) · Maven · Lombok · Knife4j

## 环境要求

- JDK 17（或更高，Maven 会自动以 `release 17` 产出 17 字节码）
- Maven 3.6+
- PostgreSQL（本地/远程，数据库名 `dev_log`）

## 快速启动

```bash
cd backend-java

# 1. 首次运行：复制配置模板（application-dev.yml 含敏感信息、已被 .gitignore 忽略，clone 后不存在）
cp src/main/resources/application-dev.example.yml src/main/resources/application-dev.yml

# 2. 编辑 application-dev.yml：
#    - 数据库连接（url / username），密码走环境变量 DB_PASSWORD，不要写进文件
#    - JWT 密钥 jwt.secret（生产环境替换为 ≥32 字节随机串）
# 本地启动前设置密码环境变量：
#    Windows:  set DB_PASSWORD=你的密码
#    Linux/macOS: export DB_PASSWORD=你的密码

# 3. 启动
mvn spring-boot:run
```

- 启动时会自动执行 `src/main/resources/schema.sql` 建表（脚本内用 `IF NOT EXISTS` 保证幂等）。
- 接口文档（Knife4j）：http://localhost:8080/doc.html
- 默认端口：`8080`

## 目录结构

```
backend-java/
├── src/main/java/com/devlog/
│   ├── BackendJavaApplication.java   # 启动类
│   ├── config/                       # Security / WebClient / MyBatis 等配置
│   ├── controller/                   # REST 接口层
│   ├── service/                      # 业务逻辑
│   ├── mapper/                       # MyBatis-Plus Mapper
│   ├── entity/ dto/ vo/              # 实体 / 传输对象
│   ├── common/                       # 统一返回体、全局异常、ResultCode
│   ├── exception/                    # 业务异常
│   └── client/                       # WebClient 调用 ai-python-service 的封装
├── src/main/resources/
│   ├── application.yml               # 基础配置（非敏感，可提交）
│   ├── application-dev.example.yml   # 本地开发配置模板（可提交）
│   ├── application-dev.yml           # 本地开发配置（含敏感信息，已被 gitignore）
│   └── schema.sql                    # 建表脚本（幂等，启动时自动执行）
└── src/test/                         # 单元测试（不依赖数据库 / Python 服务）
```

## 对外接口

完整接口清单见 [`docs/Java后端接口清单.md`](../docs/Java后端接口清单.md)。

## 说明

- 跨服务调用走 `WebClient`，AI 服务地址在 `application.yml` 的 `ai-service.base-url` 配置（默认 `http://127.0.0.1:8000`，Windows 下用 `127.0.0.1` 而非 `localhost` 避免 IPv6 解析问题）。
- 敏感信息（数据库密码、JWT 密钥）一律放 `application-dev.yml`（已 gitignore）或环境变量，禁止提交。
