# 제주 여행지·리뷰 관리 시스템

제주 여행지를 카테고리·권역별로 등록하고, 리뷰를 남기고, 여행지를 묶어 코스와 예산을 짜는 웹 기반 데이터베이스 응용시스템입니다.
(데이터베이스 응용시스템 설계 및 구현 프로젝트 과제)

제주 여행 추천 서비스 OHRAGO의 장소·코스 테이블 구조(PostgreSQL)를 수업 조건(TiDB Cloud, 테이블 5개 이하)에 맞게 옮긴 버전입니다.
로그인, 추천 엔진, 커뮤니티 등은 포함하지 않습니다.

- 공개 URL: https://jeju-spot-app-ax9hajjoijvldbzj6jrfh8.streamlit.app/
- 기술: Streamlit(웹) · TiDB Cloud(MySQL 호환 클라우드 DB) · SQLAlchemy + PyMySQL · Streamlit Community Cloud(배포)

## 기능

| 메뉴 | 내용 |
| --- | --- |
| 여행지 조회 | 키워드 검색(여행지명·소개), 카테고리·권역 조건 검색, 목록, 지도, 행 선택 시 상세 정보와 리뷰 |
| 여행지 등록 | 입력 폼, 필수값·중복 이름 검증 |
| 여행지 수정 | 기존 값이 채워진 수정 폼 |
| 여행지 삭제 | 삭제 확인 창, 연결된 리뷰·코스 일정 건수 안내 후 함께 삭제 |
| 코스 관리 | 코스 생성·수정·삭제, 일정(여행지) 추가·삭제, 예상 비용 합계와 1인당 금액, 코스 지도 |
| 리뷰 관리 | 여행지별 리뷰 목록·추가·삭제 |
| 카테고리 관리 | 목록·추가·삭제(여행지가 남아 있으면 삭제 불가) |

## 데이터베이스

테이블 5개, 1:N 관계 4개입니다. 정의는 [`schema.sql`](schema.sql), 샘플 데이터는 [`seed.sql`](seed.sql)에 있습니다.

```
category    (category_id PK, name UNIQUE, description)
   │ 1:N
spot        (spot_id PK, category_id FK → category, name UNIQUE, region, address, lat, lng, description, created_at)
   │ 1:N                                   │ 1:N
review      (review_id PK, spot_id FK,     course_item (item_id PK, course_id FK → course, spot_id FK → spot,
             reviewer, rating 1~5,                      day_index, cost, memo, created_at)
             content, visited_on,              │ N:1
             created_at)                   course      (course_id PK, title, start_date, end_date, companion,
                                                        headcount, memo, created_at)
```

- `spot.category_id` → `category` : `ON DELETE RESTRICT` (여행지가 있는 카테고리는 삭제 불가)
- `review.spot_id`, `course_item.spot_id` → `spot` : `ON DELETE CASCADE`
- `course_item.course_id` → `course` : `ON DELETE CASCADE`
- course와 spot의 N:M 관계를 course_item으로 풀었습니다.
- 평균 평점, 리뷰 수, 코스 비용 합계는 저장하지 않고 조회할 때 계산합니다.

앱을 처음 실행하면 테이블이 없을 때 자동으로 만들고, 비어 있으면 샘플 데이터(카테고리 8, 여행지 16, 리뷰 16, 코스 2, 일정 8건)를 넣습니다.
여행지의 이름·권역·주소·좌표는 OHRAGO 개발용 장소 시드에서 가져왔고, 소개·리뷰·코스·비용은 과제용 예시 값입니다.

## 로컬 실행 방법

1. Python 3.10 이상에서 패키지 설치

   ```bash
   pip install -r requirements.txt
   ```

2. DB 접속 정보 입력: `.streamlit/secrets.toml.example`을 `.streamlit/secrets.toml`로 복사하고,
   TiDB Cloud 콘솔의 **Connect** 창에 나오는 host · username · password · database 값으로 바꿉니다.
   (`secrets.toml`은 `.gitignore`에 들어 있어 GitHub에 올라가지 않습니다.)

3. 실행

   ```bash
   streamlit run app.py
   ```

4. (선택) 자동 테스트: 모든 메뉴 화면, 등록→검색→수정→삭제, 코스 생성→일정 추가→삭제 흐름을 검사합니다.
   접속된 DB에 '테스트용' 여행지와 코스를 한 건씩 만들었다가 지웁니다.

   ```bash
   pip install pytest
   python -m pytest test_app.py
   ```

## 배포 (Streamlit Community Cloud)

1. 이 저장소를 GitHub에 올립니다.
2. <https://share.streamlit.io> 에서 GitHub 계정으로 로그인 → **Create app** → "Yup, I have an app" → 저장소·브랜치와 `app.py` 선택
3. **Advanced settings → Secrets**에 `secrets.toml` 내용을 그대로 붙여 넣고 **Deploy**

## 파일 구성

| 파일 | 설명 |
| --- | --- |
| `app.py` | 웹 화면과 SQL (CRUD) |
| `schema.sql` | 테이블 정의 (PK·FK·UNIQUE·CHECK) |
| `seed.sql` | 샘플 데이터 |
| `test_app.py` | 화면 단위 자동 테스트 |
| `requirements.txt` | 사용 패키지 |
| `.streamlit/secrets.toml.example` | DB 접속 정보 양식 |
| `.streamlit/config.toml` | 화면 테마 색 |
