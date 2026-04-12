CREATE TABLE blog_sources (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    name       VARCHAR(100)  NOT NULL,
    url        VARCHAR(500)  NOT NULL UNIQUE,
    platform   VARCHAR(50)   NOT NULL DEFAULT '其他',
    is_active  TINYINT       NOT NULL DEFAULT 1,
    created_at DATETIME      NOT NULL DEFAULT NOW()
) CHARSET=utf8mb4;

CREATE TABLE blog_posts (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    source_id  INT           NOT NULL,
    post_id    VARCHAR(255)  NOT NULL,
    content    TEXT,
    ai_content TEXT,
    post_date  DATETIME,
    fetched_at DATETIME      NOT NULL DEFAULT NOW(),
    UNIQUE KEY uk_source_post (source_id, post_id)
) CHARSET=utf8mb4;
