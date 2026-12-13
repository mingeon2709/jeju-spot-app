"""제주 여행지·리뷰 관리 시스템 — Streamlit + TiDB Cloud

OHRAGO 프로덕션의 장소(places)·코스(courses, course_items) 구조를 수업용으로 옮긴 버전.
테이블: category 1:N spot 1:N review, course 1:N course_item N:1 spot
(정의는 schema.sql, 샘플 데이터는 seed.sql)
"""
from pathlib import Path

import certifi
import pandas as pd
import streamlit as st
from sqlalchemy.exc import IntegrityError
from sqlalchemy.sql import text

st.set_page_config(page_title="제주 여행지·리뷰 관리", page_icon="🍊", layout="wide")

BASE = Path(__file__).parent
# OHRAGO 프로덕션과 같은 15개 권역
REGIONS = ["제주시내", "애월", "조천", "구좌", "한림", "한경", "서귀포시내", "중문",
           "안덕", "대정", "남원", "표선", "성산", "우도", "추자도"]
COMPANIONS = ["연인", "가족", "친구", "혼자", "반려동물"]

# ---------------------------------------------------------------- DB 연결
try:
    host = st.secrets["connections"]["tidb"]["host"]
except Exception:
    st.error("DB 접속 정보가 없습니다. `.streamlit/secrets.toml`에 [connections.tidb]를 넣어 주세요. (README 참고)")
    st.stop()

# TiDB Cloud는 TLS 접속이 필수다. 내 PC의 MySQL로 개발할 때만 TLS 없이 붙는다.
connect_args = {} if host in ("127.0.0.1", "localhost") else {"ssl": {"ca": certifi.where()}}
conn = st.connection("tidb", type="sql", connect_args=connect_args, pool_pre_ping=True, pool_recycle=300)


def query(sql, **params):
    """SELECT 결과를 DataFrame으로 돌려준다. 값은 모두 바인드 변수(:name)로 전달한다."""
    # ttl=0: 캐시하지 않는다 — 추가·수정·삭제 직후에도 항상 최신 데이터를 보여주기 위해
    return conn.query(sql, params=params, ttl=0, show_spinner=False)


def execute(sql, **params):
    """INSERT / UPDATE / DELETE 한 문장을 실행하고 커밋한다."""
    with conn.session as s:
        s.execute(text(sql), params)
        s.commit()


@st.cache_resource
def init_db():
    """서버가 처음 뜰 때 한 번: 테이블이 없으면 만들고, 비어 있으면 샘플 데이터를 넣는다."""

    def run(filename):
        # shortcut: ';'로 문장을 나눈다 — SQL 파일의 문자열·주석 안에 ';'를 쓰게 되면 SQL 파서로 교체
        with conn.session as s:
            for stmt in (BASE / filename).read_text(encoding="utf-8").split(";"):
                if stmt.strip():
                    s.connection().exec_driver_sql(stmt)
            s.commit()

    run("schema.sql")
    if query("SELECT COUNT(*) AS n FROM category").n[0] == 0:
        run("seed.sql")


init_db()


# ---------------------------------------------------------------- 공용 UI
def flash(message):
    """화면을 새로 그린 뒤에도 처리 결과 메시지가 보이게 한다."""
    st.session_state["flash"] = message
    st.rerun()


def pick(label, df, id_col, default=None, key=None):
    """(id, name) 표에서 이름으로 한 행을 고르는 선택 상자. 고른 행의 id(int)를 돌려준다. 표가 비면 None.

    name 컬럼은 UNIQUE라서 이름 → id 대응이 항상 하나다.
    """
    ids = dict(zip(df["name"], df[id_col].tolist()))
    index = list(ids.values()).index(default) if default in ids.values() else 0
    return ids.get(st.selectbox(label, list(ids), index=index, key=key))


def categories():
    return query("SELECT category_id, name FROM category ORDER BY name")


def pick_spot(label="여행지 선택"):
    spot_id = pick(label, query("SELECT spot_id, name FROM spot ORDER BY name"), "spot_id")
    if spot_id is None:
        st.info("등록된 여행지가 없습니다. 먼저 여행지를 등록하세요.")
        st.stop()
    return spot_id


def spot_form(key, submit_label, row=None):
    """등록·수정 공용 입력 폼. 제출되고 검증을 통과하면 입력값 dict, 아니면 None."""
    cats = categories()
    if cats.empty:
        st.info("카테고리가 없습니다. 먼저 카테고리를 추가하세요.")
        return None
    with st.form(key):
        name = st.text_input("여행지명 *", value="" if row is None else row["name"], max_chars=100)
        category_id = pick("카테고리 *", cats, "category_id", default=None if row is None else int(row["category_id"]))
        region = st.selectbox("권역 *", REGIONS, index=0 if row is None else REGIONS.index(row["region"]))
        address = st.text_input("주소", value="" if row is None else (row["address"] or ""), max_chars=200)
        c_lat, c_lng = st.columns(2)  # 좌표 범위는 제주도 안으로 제한
        lat = c_lat.number_input("위도 (지도 표시용, 선택)", min_value=33.0, max_value=34.2, format="%.4f",
                                 value=None if row is None or pd.isna(row["lat"]) else float(row["lat"]))
        lng = c_lng.number_input("경도 (지도 표시용, 선택)", min_value=126.0, max_value=127.1, format="%.4f",
                                 value=None if row is None or pd.isna(row["lng"]) else float(row["lng"]))
        description = st.text_area("소개", value="" if row is None else (row["description"] or ""), max_chars=1000)
        submitted = st.form_submit_button(submit_label, type="primary")
    if not submitted:
        return None
    if not name.strip():
        st.error("여행지명은 필수입니다.")
        return None
    if (lat is None) != (lng is None):
        st.error("위도와 경도는 둘 다 입력하거나 둘 다 비워 두세요.")
        return None
    return dict(name=name.strip(), category_id=category_id, region=region, address=address.strip() or None,
                lat=lat, lng=lng, description=description.strip() or None)


@st.dialog("삭제 확인")
def confirm_delete_spot(spot_id, name, review_count, item_count):
    st.warning(f"'{name}'을(를) 삭제하시겠습니까?  \n"
               f"연결된 리뷰 {review_count}건과 코스 일정 {item_count}건도 함께 삭제되며 되돌릴 수 없습니다.")
    cancel, ok = st.columns(2)
    if cancel.button("취소"):
        st.rerun()
    if ok.button("삭제하기", type="primary"):
        execute("DELETE FROM spot WHERE spot_id = :id", id=spot_id)  # 리뷰·코스 일정은 FK의 ON DELETE CASCADE로 함께 삭제
        flash(f"'{name}'을(를) 삭제했습니다.")


# ---------------------------------------------------------------- 화면
def page_search():
    st.header("여행지 조회")
    stat = query("""
        SELECT (SELECT COUNT(*) FROM spot)                   AS spots,
               (SELECT COUNT(*) FROM review)                 AS reviews,
               (SELECT ROUND(AVG(rating), 1) FROM review)    AS avg_rating
    """).iloc[0]
    m1, m2, m3 = st.columns(3)
    m1.metric("등록 여행지", f"{int(stat.spots)}곳")
    m2.metric("등록 리뷰", f"{int(stat.reviews)}건")
    m3.metric("전체 평균 평점", "-" if stat.avg_rating is None else f"{float(stat.avg_rating):.1f} / 5")

    cats = categories()
    cat_names = dict(zip(cats.category_id.tolist(), cats.name))
    c1, c2, c3 = st.columns([2, 1, 1])
    keyword = c1.text_input("검색어 (여행지명·소개)", placeholder="예: 폭포").strip()
    category_id = c2.selectbox("카테고리", [0, *cat_names], format_func=lambda i: cat_names.get(i, "전체"))
    region = c3.selectbox("권역", ["", *REGIONS], format_func=lambda r: r or "전체")

    df = query("""
        SELECT s.spot_id, s.name, c.name AS category, s.region, s.lat, s.lng,
               COUNT(r.review_id)       AS review_count,
               ROUND(AVG(r.rating), 1)  AS avg_rating
        FROM spot s
        JOIN category c    ON c.category_id = s.category_id
        LEFT JOIN review r ON r.spot_id = s.spot_id
        WHERE (:keyword = '' OR s.name LIKE :pattern OR s.description LIKE :pattern)
          AND (:category_id = 0 OR s.category_id = :category_id)
          AND (:region = '' OR s.region = :region)
        GROUP BY s.spot_id, s.name, c.name, s.region, s.lat, s.lng
        ORDER BY s.name
    """, keyword=keyword, pattern=f"%{keyword}%", category_id=category_id, region=region)

    st.subheader(f"검색 결과 (총 {len(df)}건)")
    if df.empty:
        st.info("조건에 맞는 여행지가 없습니다.")
        return
    df["avg_rating"] = df["avg_rating"].astype(float)  # DECIMAL → 숫자 (리뷰가 없으면 빈칸)
    event = st.dataframe(
        df, hide_index=True, on_select="rerun", selection_mode="single-row",
        column_order=["spot_id", "name", "category", "region", "review_count", "avg_rating"],
        column_config={
            "spot_id": "ID", "name": "여행지명", "category": "카테고리", "region": "권역",
            "review_count": "리뷰 수",
            "avg_rating": st.column_config.NumberColumn("평균 평점", format="%.1f"),
        },
    )
    if not event.selection.rows:
        st.caption("표에서 행을 선택하면 상세 정보와 리뷰가 아래에 표시됩니다.")
        st.map(df.dropna(subset=["lat", "lng"]), latitude="lat", longitude="lng")  # 검색 결과 위치
        return

    spot_id = int(df.spot_id.iloc[event.selection.rows[0]])
    spot = query("""
        SELECT s.name, c.name AS category, s.region, s.address, s.description, s.created_at
        FROM spot s JOIN category c ON c.category_id = s.category_id
        WHERE s.spot_id = :id
    """, id=spot_id).iloc[0]
    st.subheader(f"{spot['name']} 상세 정보")
    st.markdown(f"**카테고리** {spot.category} · **권역** {spot.region} · **주소** {spot.address or '-'} · "
                f"**등록일** {spot.created_at:%Y-%m-%d}")
    st.write(spot.description or "소개가 없습니다.")
    reviews = query("""
        SELECT reviewer, rating, content, visited_on FROM review
        WHERE spot_id = :id ORDER BY created_at DESC, review_id DESC
    """, id=spot_id)
    st.markdown(f"**리뷰 {len(reviews)}건**")
    st.dataframe(reviews, hide_index=True,
                 column_config={"reviewer": "작성자", "rating": "평점", "content": "내용", "visited_on": "방문일"})


def page_add():
    st.header("여행지 등록")
    n = st.session_state.setdefault("add_form_n", 0)  # 등록에 성공했을 때만 폼을 비우기 위한 번호
    data = spot_form(f"add_{n}", "등록하기")
    if data:
        try:
            execute("""
                INSERT INTO spot (name, category_id, region, address, lat, lng, description)
                VALUES (:name, :category_id, :region, :address, :lat, :lng, :description)
            """, **data)
        except IntegrityError:
            st.error(f"'{data['name']}'은(는) 이미 등록된 여행지명입니다.")
            return
        st.session_state["add_form_n"] += 1
        flash(f"'{data['name']}'을(를) 등록했습니다.")


def page_edit():
    st.header("여행지 수정")
    spot_id = pick_spot("수정할 여행지")
    row = query("SELECT * FROM spot WHERE spot_id = :id", id=spot_id).iloc[0]
    data = spot_form(f"edit_{spot_id}", "수정하기", row)
    if data:
        try:
            execute("""
                UPDATE spot
                SET name = :name, category_id = :category_id, region = :region,
                    address = :address, lat = :lat, lng = :lng, description = :description
                WHERE spot_id = :id
            """, id=spot_id, **data)
        except IntegrityError:
            st.error(f"'{data['name']}'은(는) 다른 여행지가 이미 쓰고 있는 이름입니다.")
            return
        flash(f"'{data['name']}' 정보를 수정했습니다.")


def page_delete():
    st.header("여행지 삭제")
    spot_id = pick_spot("삭제할 여행지")
    row = query("""
        SELECT s.name, c.name AS category, s.region,
               (SELECT COUNT(*) FROM review r      WHERE r.spot_id = s.spot_id) AS review_count,
               (SELECT COUNT(*) FROM course_item i WHERE i.spot_id = s.spot_id) AS item_count
        FROM spot s JOIN category c ON c.category_id = s.category_id
        WHERE s.spot_id = :id
    """, id=spot_id).iloc[0]
    st.write(f"**{row['name']}** · {row.category} · {row.region} · 리뷰 {row.review_count}건 · 코스 일정 {row.item_count}건")
    if st.button("삭제하기", type="primary"):
        confirm_delete_spot(spot_id, row["name"], int(row.review_count), int(row.item_count))


def page_reviews():
    st.header("리뷰 관리")
    spot_id = pick_spot()
    reviews = query("""
        SELECT review_id, reviewer, rating, content, visited_on FROM review
        WHERE spot_id = :id ORDER BY created_at DESC, review_id DESC
    """, id=spot_id)
    st.dataframe(reviews, hide_index=True,
                 column_config={"review_id": "ID", "reviewer": "작성자", "rating": "평점",
                                "content": "내용", "visited_on": "방문일"})

    left, right = st.columns(2)
    with left, st.form(f"review_add_{spot_id}", clear_on_submit=True):
        st.subheader("리뷰 추가")
        reviewer = st.text_input("작성자 *", max_chars=50)
        rating = st.slider("평점 *", 1, 5, 5)  # 1~5 범위를 입력 단계에서 강제
        content = st.text_area("내용", max_chars=500)
        visited_on = st.date_input("방문일", value=None, max_value="today")
        if st.form_submit_button("리뷰 등록", type="primary"):
            if not reviewer.strip():
                st.error("작성자는 필수입니다.")
            else:
                execute("""
                    INSERT INTO review (spot_id, reviewer, rating, content, visited_on)
                    VALUES (:spot_id, :reviewer, :rating, :content, :visited_on)
                """, spot_id=spot_id, reviewer=reviewer.strip(), rating=rating,
                        content=content.strip() or None, visited_on=visited_on)
                flash("리뷰를 등록했습니다.")
    with right:
        st.subheader("리뷰 삭제")
        if reviews.empty:
            st.info("이 여행지에는 리뷰가 없습니다.")
            return
        ids = {f"#{r.review_id} {r.reviewer} (평점 {r.rating})": int(r.review_id) for r in reviews.itertuples()}
        review_id = ids[st.selectbox("삭제할 리뷰", list(ids))]
        if st.checkbox("이 리뷰를 삭제합니다 (되돌릴 수 없음)") and st.button("리뷰 삭제"):
            execute("DELETE FROM review WHERE review_id = :id", id=review_id)
            flash("리뷰를 삭제했습니다.")


def course_form(key, submit_label, row=None):
    """코스 등록·수정 공용 입력 폼. 제출되고 검증을 통과하면 입력값 dict, 아니면 None."""
    with st.form(key):
        title = st.text_input("코스 이름 *", value="" if row is None else row["title"], max_chars=40)
        c1, c2 = st.columns(2)
        start_date = c1.date_input("시작일 *", value="today" if row is None else row["start_date"])
        end_date = c2.date_input("종료일 *", value="today" if row is None else row["end_date"])
        companion = c1.selectbox("동행 *", COMPANIONS, index=0 if row is None else COMPANIONS.index(row["companion"]))
        headcount = c2.number_input("인원 *", min_value=1, max_value=30, value=1 if row is None else int(row["headcount"]))
        memo = st.text_input("메모", value="" if row is None else (row["memo"] or ""), max_chars=500)
        submitted = st.form_submit_button(submit_label, type="primary")
    if not submitted:
        return None
    if not title.strip():
        st.error("코스 이름은 필수입니다.")
        return None
    if end_date < start_date:
        st.error("종료일은 시작일보다 빠를 수 없습니다.")
        return None
    return dict(title=title.strip(), start_date=start_date, end_date=end_date, companion=companion,
                headcount=int(headcount), memo=memo.strip() or None)


def page_courses():
    st.header("코스 관리")
    with st.expander("새 코스 만들기"):
        n = st.session_state.setdefault("course_form_n", 0)
        data = course_form(f"course_add_{n}", "코스 만들기")
        if data:
            execute("""
                INSERT INTO course (title, start_date, end_date, companion, headcount, memo)
                VALUES (:title, :start_date, :end_date, :companion, :headcount, :memo)
            """, **data)
            st.session_state["course_form_n"] += 1
            flash(f"코스 '{data['title']}'을(를) 만들었습니다.")

    # 코스 이름은 중복될 수 있어 번호를 붙여 구분한다
    course_id = pick("코스 선택", query("""
        SELECT course_id, CONCAT(title, ' (#', course_id, ')') AS name
        FROM course ORDER BY start_date DESC, course_id DESC
    """), "course_id")
    if course_id is None:
        st.info("등록된 코스가 없습니다. 위에서 새 코스를 만들어 보세요.")
        return
    course = query("SELECT * FROM course WHERE course_id = :id", id=course_id).iloc[0]
    items = query("""
        SELECT i.item_id, i.day_index, s.name, s.region, i.cost, i.memo, s.lat, s.lng
        FROM course_item i JOIN spot s ON s.spot_id = i.spot_id
        WHERE i.course_id = :id
        ORDER BY i.day_index, i.item_id
    """, id=course_id)

    days = (course["end_date"] - course["start_date"]).days + 1
    total, headcount = int(items.cost.sum()), int(course["headcount"])
    st.markdown(f"**기간** {course['start_date']} ~ {course['end_date']} ({days}일) · **동행** {course['companion']} · "
                f"**인원** {headcount}명" + (f" · **메모** {course['memo']}" if course["memo"] else ""))
    m1, m2, m3 = st.columns(3)
    m1.metric("일정", f"{len(items)}곳")
    m2.metric("예상 비용 합계", f"{total:,}원")
    m3.metric("1인당", f"{total // headcount:,}원")
    st.dataframe(items, hide_index=True, column_order=["day_index", "name", "region", "cost", "memo"],
                 column_config={"day_index": "일차", "name": "여행지", "region": "권역", "memo": "메모",
                                "cost": st.column_config.NumberColumn("비용(원)", format="localized")})
    st.map(items.dropna(subset=["lat", "lng"]), latitude="lat", longitude="lng")

    left, right = st.columns(2)
    with left, st.form(f"item_add_{course_id}", clear_on_submit=True):
        st.subheader("일정 추가")
        spot_id = pick("여행지 *", query("SELECT spot_id, name FROM spot ORDER BY name"), "spot_id")
        day_index = st.number_input("일차 *", min_value=1, max_value=days, value=1)
        cost = st.number_input("예상 비용(원)", min_value=0, step=1000, value=0)
        memo = st.text_input("메모", max_chars=200)
        if st.form_submit_button("일정 추가", type="primary"):
            if spot_id is None:
                st.error("먼저 여행지를 등록하세요.")
            else:
                execute("""
                    INSERT INTO course_item (course_id, spot_id, day_index, cost, memo)
                    VALUES (:course_id, :spot_id, :day_index, :cost, :memo)
                """, course_id=course_id, spot_id=spot_id, day_index=int(day_index), cost=int(cost),
                        memo=memo.strip() or None)
                flash("일정을 추가했습니다.")
    with right:
        st.subheader("일정 삭제")
        if items.empty:
            st.info("이 코스에는 아직 일정이 없습니다.")
        else:
            ids = {f"{r.day_index}일차 {r.name} (#{r.item_id})": int(r.item_id) for r in items.itertuples()}
            item_id = ids[st.selectbox("삭제할 일정", list(ids))]
            if st.button("일정 삭제"):
                execute("DELETE FROM course_item WHERE item_id = :id", id=item_id)
                flash("일정을 삭제했습니다.")

    with st.expander("코스 수정·삭제"):
        data = course_form(f"course_edit_{course_id}", "코스 수정", course)
        if data:
            # 기간을 줄이면 범위를 벗어나는 일차의 일정이 남으므로 막는다
            new_days = (data["end_date"] - data["start_date"]).days + 1
            if not items.empty and int(items.day_index.max()) > new_days:
                st.error(f"{int(items.day_index.max())}일차 일정이 있어 기간을 {new_days}일로 줄일 수 없습니다.")
            else:
                execute("""
                    UPDATE course
                    SET title = :title, start_date = :start_date, end_date = :end_date,
                        companion = :companion, headcount = :headcount, memo = :memo
                    WHERE course_id = :id
                """, id=course_id, **data)
                flash(f"코스 '{data['title']}'을(를) 수정했습니다.")
        if st.checkbox(f"일정 {len(items)}건과 함께 이 코스를 삭제합니다 (되돌릴 수 없음)") and st.button("코스 삭제"):
            execute("DELETE FROM course WHERE course_id = :id", id=course_id)  # 일정은 ON DELETE CASCADE
            flash(f"코스 '{course['title']}'을(를) 삭제했습니다.")


def page_categories():
    st.header("카테고리 관리")
    cats = query("""
        SELECT c.category_id, c.name, c.description, COUNT(s.spot_id) AS spot_count
        FROM category c LEFT JOIN spot s ON s.category_id = c.category_id
        GROUP BY c.category_id, c.name, c.description
        ORDER BY c.name
    """)
    st.dataframe(cats, hide_index=True,
                 column_config={"category_id": "ID", "name": "카테고리명", "description": "설명", "spot_count": "여행지 수"})

    left, right = st.columns(2)
    with left, st.form("category_add", clear_on_submit=True):
        st.subheader("카테고리 추가")
        name = st.text_input("카테고리명 *", max_chars=50)
        description = st.text_input("설명", max_chars=200)
        if st.form_submit_button("추가", type="primary"):
            if not name.strip():
                st.error("카테고리명은 필수입니다.")
            else:
                try:
                    execute("INSERT INTO category (name, description) VALUES (:name, :description)",
                            name=name.strip(), description=description.strip() or None)
                except IntegrityError:
                    st.error(f"'{name.strip()}'은(는) 이미 있는 카테고리입니다.")
                else:
                    flash(f"카테고리 '{name.strip()}'을(를) 추가했습니다.")
    with right:
        st.subheader("카테고리 삭제")
        category_id = pick("삭제할 카테고리", cats, "category_id")
        if category_id is not None and st.button("카테고리 삭제"):
            try:
                execute("DELETE FROM category WHERE category_id = :id", id=category_id)
            except IntegrityError:  # FK의 ON DELETE RESTRICT가 막아 준다
                st.error("이 카테고리에 속한 여행지가 있어 삭제할 수 없습니다. 여행지를 먼저 옮기거나 삭제하세요.")
            else:
                flash("카테고리를 삭제했습니다.")


PAGES = {
    "여행지 조회": page_search,
    "여행지 등록": page_add,
    "여행지 수정": page_edit,
    "여행지 삭제": page_delete,
    "코스 관리": page_courses,
    "리뷰 관리": page_reviews,
    "카테고리 관리": page_categories,
}

st.sidebar.title("🍊 제주 여행지·리뷰 관리")
page = st.sidebar.radio("메뉴", list(PAGES))
st.sidebar.caption("데이터베이스 응용시스템 프로젝트 · Streamlit + TiDB Cloud  \n"
                   "OHRAGO의 장소·코스 구조를 수업용으로 옮긴 버전입니다. 리뷰·코스·비용은 예시 값입니다.")
if "flash" in st.session_state:
    st.success(st.session_state.pop("flash"))
PAGES[page]()
