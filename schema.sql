-- 제주 여행지·리뷰 관리 시스템: 테이블 정의 (TiDB Cloud / MySQL 문법)
-- OHRAGO 프로덕션(PostgreSQL)의 places · courses · course_items 구조를 수업용으로 옮긴 것이다.
-- 관계: category 1:N spot, spot 1:N review, course 1:N course_item, spot 1:N course_item

CREATE TABLE IF NOT EXISTS category (
    category_id INT          NOT NULL AUTO_INCREMENT,
    name        VARCHAR(50)  NOT NULL,
    description VARCHAR(200),
    PRIMARY KEY (category_id),
    UNIQUE KEY uq_category_name (name)
);

CREATE TABLE IF NOT EXISTS spot (
    spot_id     INT          NOT NULL AUTO_INCREMENT,
    category_id INT          NOT NULL,
    name        VARCHAR(100) NOT NULL,
    region      VARCHAR(20)  NOT NULL,
    address     VARCHAR(200),
    lat         DOUBLE,
    lng         DOUBLE,
    description VARCHAR(1000),
    created_at  DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (spot_id),
    UNIQUE KEY uq_spot_name (name),
    -- 여행지가 남아 있는 카테고리는 삭제할 수 없다
    CONSTRAINT fk_spot_category FOREIGN KEY (category_id)
        REFERENCES category (category_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS review (
    review_id  INT          NOT NULL AUTO_INCREMENT,
    spot_id    INT          NOT NULL,
    reviewer   VARCHAR(50)  NOT NULL,
    rating     TINYINT      NOT NULL,
    content    VARCHAR(500),
    visited_on DATE,
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (review_id),
    -- 여행지를 삭제하면 그 여행지의 리뷰도 함께 삭제된다
    CONSTRAINT fk_review_spot FOREIGN KEY (spot_id)
        REFERENCES spot (spot_id) ON DELETE CASCADE,
    -- TiDB는 tidb_enable_check_constraint 가 꺼져 있으면 CHECK를 검사하지 않으므로 앱에서도 1~5를 강제한다
    CONSTRAINT chk_review_rating CHECK (rating BETWEEN 1 AND 5)
);

CREATE TABLE IF NOT EXISTS course (
    course_id  INT          NOT NULL AUTO_INCREMENT,
    title      VARCHAR(40)  NOT NULL,
    start_date DATE         NOT NULL,
    end_date   DATE         NOT NULL,
    companion  VARCHAR(10)  NOT NULL,
    headcount  TINYINT      NOT NULL DEFAULT 1,
    memo       VARCHAR(500),
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (course_id),
    CONSTRAINT chk_course_dates CHECK (end_date >= start_date),
    CONSTRAINT chk_course_headcount CHECK (headcount BETWEEN 1 AND 30)
);

CREATE TABLE IF NOT EXISTS course_item (
    item_id    INT          NOT NULL AUTO_INCREMENT,
    course_id  INT          NOT NULL,
    spot_id    INT          NOT NULL,
    day_index  TINYINT      NOT NULL,
    cost       INT          NOT NULL DEFAULT 0,
    memo       VARCHAR(200),
    created_at DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (item_id),
    -- 코스를 삭제하면 일정도 함께 삭제된다
    CONSTRAINT fk_item_course FOREIGN KEY (course_id)
        REFERENCES course (course_id) ON DELETE CASCADE,
    -- 여행지를 삭제하면 그 여행지가 들어간 일정도 함께 삭제된다
    CONSTRAINT fk_item_spot FOREIGN KEY (spot_id)
        REFERENCES spot (spot_id) ON DELETE CASCADE
);
