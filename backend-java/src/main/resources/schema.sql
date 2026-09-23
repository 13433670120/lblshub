-- 阶段二建表脚本（由 Spring SQL Init 在启动时自动执行，幂等）
-- 说明：user 是 PostgreSQL 保留字，表名需用双引号包裹

CREATE TABLE IF NOT EXISTS "user" (
    id          BIGSERIAL PRIMARY KEY,
    username    VARCHAR(64)  NOT NULL UNIQUE,
    password    VARCHAR(128) NOT NULL,
    nickname    VARCHAR(64),
    email       VARCHAR(128),
    role        VARCHAR(32)  NOT NULL DEFAULT 'USER',
    create_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT     NOT NULL DEFAULT 0
);

-- 开发日志表：type 区分学习/开发/问题，status 区分 DRAFT 草稿 / PUBLISHED 已发布
CREATE TABLE IF NOT EXISTS dev_log (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT       NOT NULL,
    title       VARCHAR(200) NOT NULL,
    content     TEXT,
    type        VARCHAR(32)  NOT NULL,
    status      VARCHAR(32)  NOT NULL DEFAULT 'DRAFT',
    create_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT     NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_dev_log_user_id ON dev_log (user_id);
CREATE INDEX IF NOT EXISTS idx_dev_log_type ON dev_log (type);
CREATE INDEX IF NOT EXISTS idx_dev_log_create_time ON dev_log (create_time);

-- 标签表：纯标签，「分类」由 dev_log.type 承担
CREATE TABLE IF NOT EXISTS tag (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT      NOT NULL,
    name        VARCHAR(64) NOT NULL,
    create_time TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT    NOT NULL DEFAULT 0
);
-- 同一用户下标签名唯一：部分唯一索引，仅约束未删除记录，与逻辑删除兼容
CREATE UNIQUE INDEX IF NOT EXISTS uk_tag_user_name ON tag (user_id, name) WHERE deleted = 0;

-- 日志-标签关联表：多对多中间表，随日志新增/编辑由 DevLog 模块维护
CREATE TABLE IF NOT EXISTS dev_log_tag (
    id          BIGSERIAL PRIMARY KEY,
    log_id      BIGINT    NOT NULL,
    tag_id      BIGINT    NOT NULL,
    create_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT  NOT NULL DEFAULT 0
);
-- log_id + tag_id 唯一：部分唯一索引，仅约束未删除记录，与逻辑删除兼容
CREATE UNIQUE INDEX IF NOT EXISTS uk_dev_log_tag ON dev_log_tag (log_id, tag_id) WHERE deleted = 0;

-- 知识库文档表：status 为文档解析状态机（PENDING 待解析 / PARSING 解析中 / DONE 已完成 / FAILED 失败）
CREATE TABLE IF NOT EXISTS knowledge_file (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT       NOT NULL,
    file_name   VARCHAR(255) NOT NULL,
    file_path   VARCHAR(500),
    file_type   VARCHAR(32)  NOT NULL,
    file_size   BIGINT       NOT NULL DEFAULT 0,
    status      VARCHAR(32)  NOT NULL DEFAULT 'PENDING',
    chunk_count INTEGER      NOT NULL DEFAULT 0,
    err_msg     VARCHAR(500),
    category    VARCHAR(64),
    create_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT     NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_knowledge_file_user_id ON knowledge_file (user_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_file_status ON knowledge_file (status);

-- AI 会话表：title 默认取首条 query 截断生成。
-- 说明：session 在 PostgreSQL 中为非保留关键字，可直接作表名（不同于保留字 user）。
CREATE TABLE IF NOT EXISTS session (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT       NOT NULL,
    title       VARCHAR(100),
    create_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT     NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_session_user_id ON session (user_id);

-- AI 对话记录表：trace_id / trace_info 为全链路可观测字段，阶段四由 Java 调用 Python 后落库
CREATE TABLE IF NOT EXISTS ai_chat_record (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT      NOT NULL,
    session_id  BIGINT      NOT NULL,
    query       TEXT,
    answer      TEXT,
    chat_type   VARCHAR(32),
    doc_id      BIGINT,
    trace_id    VARCHAR(64),
    trace_info  TEXT,
    create_time TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    update_time TIMESTAMP   NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted     SMALLINT    NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_ai_chat_record_user_id ON ai_chat_record (user_id);
CREATE INDEX IF NOT EXISTS idx_ai_chat_record_session_id ON ai_chat_record (session_id);
CREATE INDEX IF NOT EXISTS idx_ai_chat_record_trace_id ON ai_chat_record (trace_id);
