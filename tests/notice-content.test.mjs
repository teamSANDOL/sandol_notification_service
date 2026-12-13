import assert from "node:assert/strict";
import test from "node:test";
import { parseNoticeContent } from "../app/web/static/js/notice-content.js";

test("학교의 텍스트 본문에서 문단, 소제목, 목록, 표와 안내를 분리한다", () => {
  const content = [
    "공지를 확인해 주세요.",
    "신청은 온라인으로 진행합니다.",
    "",
    "1. 신청 안내",
    "· 제출 서류",
    "",
    "· https://www.tukorea.ac.kr/",
    "",
    "2) 온라인 신청",
    "4) 결과 확인",
    "",
    "구분 | 일시 | 장소",
    "발표 | 12월 16일 | 온라인",
    "※ 일정은 변경될 수 있습니다.",
  ].join("\r\n");
  assert.deepEqual(parseNoticeContent(content), [
    { kind: "paragraph", text: "공지를 확인해 주세요.\n신청은 온라인으로 진행합니다." },
    { kind: "heading", text: "1. 신청 안내" },
    { kind: "list", entries: [
      { number: null, text: "제출 서류" },
      { number: null, text: "https://www.tukorea.ac.kr/" },
    ] },
    { kind: "list", entries: [
      { number: 2, text: "온라인 신청" },
      { number: 4, text: "결과 확인" },
    ] },
    { kind: "table", rows: [["구분", "일시", "장소"], ["발표", "12월 16일", "온라인"]] },
    { kind: "note", text: "※ 일정은 변경될 수 있습니다." },
  ]);
});

test("열 수가 맞지 않는 표와 HTML처럼 보이는 텍스트를 그대로 보존한다", () => {
  assert.deepEqual(parseNoticeContent("구분 | 일시 | 장소\n발표 | 16일\n\n<img src=x>"), [
    { kind: "paragraph", text: "구분 | 일시 | 장소\n발표 | 16일" },
    { kind: "paragraph", text: "<img src=x>" },
  ]);
  assert.deepEqual(parseNoticeContent(" \r\n "), []);
});

test("표 안에서 열이 빠진 행이 있어도 정상 행은 표로 유지한다", () => {
  assert.deepEqual(parseNoticeContent("구분 | 시각 | 장소\n개시 | 10:00 | 온라인\n마감 | 14:00\n발표 | 16:00 | 온라인"), [
    { kind: "table", rows: [["구분", "시각", "장소"], ["개시", "10:00", "온라인"], ["마감", "14:00"], ["발표", "16:00", "온라인"]] },
  ]);
});
