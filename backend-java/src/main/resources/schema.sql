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
