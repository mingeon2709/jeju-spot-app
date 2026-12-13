"""화면 단위 자동 테스트: 모든 메뉴가 뜨는지, 등록→검색→수정→삭제가 DB에 반영되는지 확인한다.

실행: python -m pytest test_app.py   (secrets.toml 의 DB에 '테스트용' 여행지·코스를 한 건씩 만들었다가 지운다)
"""
from streamlit.testing.v1 import AppTest

NAME, RENAMED = "테스트용 여행지", "테스트용 여행지(수정)"


def open_page(menu):
    at = AppTest.from_file("app.py", default_timeout=60).run()
    at.sidebar.radio[0].set_value(menu).run()
    assert not at.exception, at.exception
    return at


def search(keyword):
    at = open_page("여행지 조회")
    at.text_input[0].set_value(keyword).run()
    return at.subheader[0].value  # "검색 결과 (총 N건)"


def test_every_page_renders():
    for menu in ["여행지 조회", "여행지 등록", "여행지 수정", "여행지 삭제", "코스 관리", "리뷰 관리", "카테고리 관리"]:
        assert open_page(menu).header[0].value == menu


def test_sample_data_and_search():
    assert search("") >= "검색 결과 (총 10건)"  # 주요 테이블 샘플 10건 이상
    assert search("해수욕장") == "검색 결과 (총 2건)"
    assert search("없는검색어zzz") == "검색 결과 (총 0건)"


def test_create_update_delete_cycle():
    # 등록
    at = open_page("여행지 등록")
    at.text_input[0].set_value(NAME)
    at.number_input[0].set_value(33.45)  # 위도만 넣으면 검증에 걸린다
    at.button[0].click().run()
    assert "둘 다" in at.error[0].value
    at.number_input[1].set_value(126.57)
    at.button[0].click().run()
    assert "등록했습니다" in at.success[0].value
    assert at.text_input[0].value == ""  # 성공하면 폼이 비워진다
    assert search(NAME) == "검색 결과 (총 1건)"

    # 같은 이름으로 다시 등록하면 UNIQUE 제약에 걸린다
    at = open_page("여행지 등록")
    at.text_input[0].set_value(NAME)
    at.button[0].click().run()
    assert "이미 등록된" in at.error[0].value

    # 이름 없이 등록하면 검증에 걸린다
    at = open_page("여행지 등록")
    at.button[0].click().run()
    assert "필수" in at.error[0].value

    # 수정
    at = open_page("여행지 수정")
    at.selectbox[0].select(NAME).run()
    assert at.text_input[0].value == NAME and at.number_input[0].value == 33.45
    at.text_input[0].set_value(RENAMED)
    at.button[0].click().run()
    assert "수정했습니다" in at.success[0].value
    assert search(RENAMED) == "검색 결과 (총 1건)"

    # 리뷰 추가 (1:N 의 N쪽)
    at = open_page("리뷰 관리")
    at.selectbox[0].select(RENAMED).run()
    at.text_input[0].set_value("테스터")
    at.button[0].click().run()
    assert "리뷰를 등록했습니다" in at.success[0].value

    # 삭제 (확인 창 → 삭제하기). 리뷰는 CASCADE로 함께 지워진다
    at = open_page("여행지 삭제")
    at.selectbox[0].select(RENAMED).run()
    assert "리뷰 1건 · 코스 일정 0건" in at.markdown[-1].value
    at.button[0].click().run()
    next(b for b in at.button if b.label == "삭제하기" and b is not at.button[0]).click().run()
    assert search("테스트용") == "검색 결과 (총 0건)"


def test_category_with_spots_cannot_be_deleted():
    at = open_page("카테고리 관리")
    at.selectbox[0].select("관광지").run()
    next(b for b in at.button if b.label == "카테고리 삭제").click().run()
    assert "삭제할 수 없습니다" in at.error[0].value


def test_course_cycle():
    """코스 만들기 → 일정 추가(합계 반영) → 코스 삭제(일정은 CASCADE)."""
    title = "테스트용 코스"
    at = open_page("코스 관리")
    at.text_input[0].set_value(title)
    at.number_input[0].set_value(2)  # 인원 2명
    next(b for b in at.button if b.label == "코스 만들기").click().run()
    assert "만들었습니다" in at.success[0].value

    at = open_page("코스 관리")
    courses = next(s for s in at.selectbox if s.label == "코스 선택")
    courses.select(next(o for o in courses.options if o.startswith(title))).run()
    assert at.metric[1].value == "0원"
    cost = next(n for n in at.number_input if n.label == "예상 비용(원)")
    cost.set_value(30000)
    next(b for b in at.button if b.label == "일정 추가").click().run()
    assert "일정을 추가했습니다" in at.success[0].value
    assert at.metric[1].value == "30,000원" and at.metric[2].value == "15,000원"

    next(c for c in at.checkbox if "이 코스를 삭제" in c.label).check().run()
    next(b for b in at.button if b.label == "코스 삭제").click().run()
    assert "삭제했습니다" in at.success[0].value
    assert not any(o.startswith(title) for s in at.selectbox if s.label == "코스 선택" for o in s.options)
