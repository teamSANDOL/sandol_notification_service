from datetime import date

from sqlalchemy import and_
from sqlalchemy.dialects import postgresql

from app.queries import escape_like, notice_filters, snippet


def sql(filters) -> str:
    return str(
        and_(*filters).compile(
            dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}
        )
    )


def test_no_filters_returns_empty_list() -> None:
    assert notice_filters() == []


def test_keyword_searches_title_and_content_case_insensitive() -> None:
    text = sql(notice_filters(q="장학"))
    assert "notices.sj ILIKE" in text
    assert "notices.content ILIKE" in text
    assert text.count("장학") == 2
    assert " OR " in text


def test_keyword_escapes_like_wildcards() -> None:
    assert escape_like("100%_a\\b") == "100\\%\\_a\\\\b"
    text = sql(notice_filters(q="100%"))
    assert "100\\%" in text and "ESCAPE" in text


def test_site_and_board_filters_are_exact() -> None:
    text = sql(notice_filters(site_id="ce", bbs_setup_seq=201))
    assert "notices.site_id = 'ce'" in text
    assert "notices.bbs_setup_seq = 201" in text


def test_period_includes_the_end_day() -> None:
    text = sql(notice_filters(date_from=date(2026, 12, 1), date_to=date(2026, 12, 3)))
    assert "notices.rgsde >= '2026-12-01 00:00:00'" in text
    assert "notices.rgsde < '2026-12-04 00:00:00'" in text


def test_after_cursor() -> None:
    assert "notices.bbs_artcl_seq > 100" in sql(notice_filters(after=100))


def test_snippet_collapses_whitespace_and_truncates() -> None:
    assert snippet(None) == ""
    assert snippet("가  나\n\n다") == "가 나 다"
    out = snippet("가" * 200, 10)
    assert out == "가" * 10 + "..."
