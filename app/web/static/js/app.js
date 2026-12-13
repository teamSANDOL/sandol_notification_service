import { renderNoticeBody } from "./notice-content.js?v=dee9e9efd6be";

const TIMEOUT_MS = 8000;
const PAGE_SIZE = 20;
const $ = (id) => document.getElementById(id);

let sites = [];
let offset = 0;
let total = 0;
let current = null;

async function getJson(path, method = "GET") {
  const response = await fetch(new URL(path, document.baseURI), {
    method,
    cache: "no-store",
    signal: AbortSignal.timeout(method === "POST" ? 20000 : TIMEOUT_MS),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const code = body?.detail?.code ?? "";
    throw new Error(`HTTP ${response.status} ${code}`.trim());
  }
  return body;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function fmt(iso) {
  return iso ? new Date(iso).toLocaleString("ko-KR") : "-";
}

async function run(statusId, task, active = () => true) {
  const status = $(statusId);
  status.textContent = "조회 중";
  try {
    const message = await task();
    if (active()) status.textContent = message ?? "";
  } catch (error) {
    if (active()) status.textContent = `실패: ${error.message}`;
  }
}

function filters() {
  const params = new URLSearchParams();
  const pairs = {
    q: $("q").value.trim(),
    site_id: $("site").value,
    bbs_setup_seq: $("board").value,
    date_from: $("date-from").value,
    date_to: $("date-to").value,
  };
  for (const [key, value] of Object.entries(pairs)) {
    if (value) params.set(key, value);
  }
  return params;
}

function restoreFromUrl() {
  const params = new URLSearchParams(location.search);
  $("q").value = params.get("q") ?? "";
  $("site").value = params.get("site_id") ?? "";
  fillBoards();
  $("board").value = params.get("bbs_setup_seq") ?? "";
  $("date-from").value = params.get("date_from") ?? "";
  $("date-to").value = params.get("date_to") ?? "";
  offset = Number(params.get("offset") ?? 0) || 0;
}

function fillSites() {
  const select = $("site");
  const selected = select.value;
  select.replaceChildren(new Option("전체", ""));
  for (const site of sites) {
    select.append(new Option(`${site.site_nm || site.site_id} (${site.count})`, site.site_id));
  }
  select.value = selected;
}

function fillBoards() {
  const select = $("board");
  select.replaceChildren(new Option("전체", ""));
  const site = sites.find((s) => s.site_id === $("site").value);
  const boards = site
    ? site.boards
    : sites.flatMap((s) => s.boards.map((b) => ({ ...b, bbs_nm: `${s.site_nm} / ${b.bbs_nm}` })));
  for (const board of boards) {
    select.append(new Option(`${board.bbs_nm} (${board.count})`, String(board.bbs_setup_seq)));
  }
}

function highlight(node, text, keyword) {
  if (!keyword) {
    node.textContent = text;
    return;
  }
  const lower = text.toLowerCase();
  const key = keyword.toLowerCase();
  let from = 0;
  for (let at = lower.indexOf(key); at !== -1; at = lower.indexOf(key, from)) {
    node.append(text.slice(from, at), el("mark", null, text.slice(at, at + key.length)));
    from = at + key.length;
  }
  node.append(text.slice(from));
}

function itemCard(item, keyword) {
  const card = el("button", "item");
  card.type = "button";
  card.setAttribute("aria-haspopup", "dialog");
  const title = el("div", "sj");
  highlight(title, item.sj, keyword);
  const info = el("div", "info");
  info.append(
    el("span", "badge", (item.site_nm || item.site_id).trim()),
    el("span", null, item.bbs_nm),
    el("span", null, item.writer ?? "작성자 없음"),
    el("span", null, fmt(item.rgsde)),
    el("span", null, `#${item.bbs_artcl_seq}`),
  );
  const snip = el("div", "snip");
  highlight(snip, item.snippet, keyword);
  card.append(title, info);
  if (item.snippet) card.append(snip);
  card.addEventListener("click", () => openDetail(item));
  return card;
}

async function loadList() {
  const params = filters();
  const keyword = params.get("q") ?? "";
  const query = new URLSearchParams(params);
  query.set("limit", String(PAGE_SIZE));
  query.set("offset", String(offset));
  const shown = new URLSearchParams(params);
  if (offset) shown.set("offset", String(offset));
  history.replaceState(null, "", shown.size ? `?${shown}` : location.pathname);

  const body = await getJson(`notices?${query}`);
  total = body.total;
  const list = $("list");
  list.replaceChildren();
  if (body.items.length === 0) {
    list.append(el("div", "empty", "조건에 맞는 공지가 없다."));
  }
  for (const item of body.items) list.append(itemCard(item, keyword));
  $("list-count").textContent = `총 ${total}건`;
  $("page").textContent = total
    ? `${offset + 1}-${Math.min(offset + PAGE_SIZE, total)} / ${total}`
    : "";
  $("prev").disabled = offset === 0;
  $("next").disabled = offset + PAGE_SIZE >= total;
  return `${body.items.length}건 표시`;
}

async function openDetail(item) {
  const detail = $("detail-section");
  const selection = { seq: item.bbs_artcl_seq };
  const active = () => detail.open && current === selection;
  current = selection;
  $("detail-sj").textContent = item.sj;
  $("detail-meta").replaceChildren();
  $("detail-content").replaceChildren();
  $("attach-list").replaceChildren();
  $("raw-json").hidden = true;
  $("attach-load").disabled = true;
  $("raw-toggle").disabled = true;
  if (!detail.open) detail.showModal();
  detail.scrollTop = 0;
  await run("detail-status", async () => {
    const body = await getJson(`notices/${selection.seq}`);
    if (!active()) return;
    $("detail-sj").textContent = body.sj;
    const meta = $("detail-meta");
    const rows = [
      ["학과", (body.site_nm || body.site_id).trim()],
      ["게시판", body.bbs_nm],
      ["작성자", body.writer ?? "-"],
      ["등록일시", fmt(body.rgsde)],
      ["글 번호", String(body.bbs_artcl_seq)],
    ];
    for (const [label, value] of rows) meta.append(el("dt", null, label), el("dd", null, value));
    renderNoticeBody($("detail-content"), body.body_blocks, body.content);
    $("raw-json").textContent = JSON.stringify(body, null, 2);
    $("attach-load").disabled = false;
    $("raw-toggle").disabled = false;
  }, active);
}

async function loadAttachments() {
  const selection = current;
  const active = () => $("detail-section").open && current === selection;
  if (!selection || !active()) return;
  const list = $("attach-list");
  list.replaceChildren();
  await run("detail-status", async () => {
    const files = await getJson(`notices/${selection.seq}/attachments`);
    if (!active()) return;
    if (files.length === 0) list.append(el("li", null, "첨부파일이 없다."));
    for (const file of files) {
      const item = el("li");
      const link = el("a", null, file.orginl_nm);
      // 서버가 https 학교 도메인만 통과시키지만 화면에서도 한 번 더 확인한다.
      if (file.down_path.startsWith("https://www.tukorea.ac.kr/")) {
        link.href = file.down_path;
        link.rel = "noopener noreferrer";
        link.target = "_blank";
        item.append(link);
      } else {
        item.append(el("span", "warn", `${file.orginl_nm} (차단된 주소)`));
      }
      list.append(item);
    }
    return `첨부 ${files.length}개`;
  }, active);
}

function search(resetOffset, refresh = false) {
  if (resetOffset) offset = 0;
  return run("list-status", async () => {
    const start = $("date-from").value;
    const end = $("date-to").value;
    if (start && end && start > end) throw new Error("시작일이 종료일보다 늦다.");

    let message = "";
    if (refresh) {
      try {
        const { status } = await getJson("notices/refresh", "POST");
        message = {
          refreshed: "학교 공지 갱신 완료",
          cached: "최근 3분 조회 결과",
          blocked: "학교 API 접근 제한 · 저장된 공지 표시",
        }[status] ?? "학교 API를 조회하지 못함 · 저장된 공지 표시";
        if (status === "refreshed" || status === "cached") {
          const board = $("board").value;
          sites = await getJson("sites");
          fillSites();
          fillBoards();
          $("board").value = board;
        }
      } catch {
        message = "학교 API를 조회하지 못함 · 저장된 공지 표시";
      }
    }
    const summary = await loadList();
    return message ? `${summary} · ${message}` : summary;
  });
}

async function init() {
  await run("list-status", async () => {
    sites = await getJson("sites");
    fillSites();
    return "";
  });
  restoreFromUrl();
  $("site").addEventListener("change", () => {
    fillBoards();
  });
  $("search-form").addEventListener("submit", (event) => {
    event.preventDefault();
    search(true, true);
  });
  $("reset").addEventListener("click", () => {
    $("search-form").reset();
    fillBoards();
    search(true);
  });
  $("prev").addEventListener("click", () => {
    offset = Math.max(0, offset - PAGE_SIZE);
    search(false);
  });
  $("next").addEventListener("click", () => {
    offset += PAGE_SIZE;
    search(false);
  });
  const detail = $("detail-section");
  detail.addEventListener("close", () => {
    if (!detail.open) current = null;
  });
  $("attach-load").addEventListener("click", loadAttachments);
  $("raw-toggle").addEventListener("click", () => {
    $("raw-json").hidden = !$("raw-json").hidden;
  });
  $("health").addEventListener("click", () =>
    run("health-status", async () => `health: ${(await getJson("health")).status}`),
  );
  await search(false);
}

init();
