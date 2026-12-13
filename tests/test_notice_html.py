from app.notice_html import parse_notice_html


def test_notice_html_preserves_structure_and_only_allows_safe_urls():
    text, blocks = parse_notice_html(
        "<h2>장학금</h2><p>신청 <strong>안내</strong> &amp; 일정</p>"
        '<img src="/CrossEditor/example.png" alt="포스터" onerror="alert(1)">'
        '<img src="//external.example/track.png"><img src="data:image/svg+xml,bad">'
        "<svg><script>malicious</script></svg><script>secret()</script>"
        '<a href="javascript:alert(1)">차단</a>'
        '<a href="https://forms.example/apply">신청</a>'
        '<table><tr><th colspan="2">일정</th></tr><tr><td rowspan="3">월</td>'
        '<td colspan="10000">화</td></tr></table>'
    )
    assert text == "장학금\n신청 안내 & 일정\n포스터 차단신청\n일정\n월\n화"
    assert blocks[0] == {"tag": "h4", "children": ["장학금"]}
    assert blocks[2] == {
        "tag": "img",
        "src": "https://www.tukorea.ac.kr/CrossEditor/example.png",
        "alt": "포스터",
    }
    assert blocks[3] == {"tag": "span", "children": ["차단"]}
    assert blocks[4]["href"] == "https://forms.example/apply"
    table = blocks[5]
    assert table["children"][0]["children"][0]["colspan"] == 2
    cells = table["children"][1]["children"]
    assert cells[0]["rowspan"] == 3
    assert "colspan" not in cells[1]


def test_notice_html_retains_the_text_fallback_and_image_only_body():
    assert parse_notice_html("한 줄\n\n두 줄") == ("한 줄\n두 줄", None)
    text, blocks = parse_notice_html('<img src="/CrossEditor/poster.jpg">')
    assert text is None
    assert blocks[0]["src"].endswith("/CrossEditor/poster.jpg")
