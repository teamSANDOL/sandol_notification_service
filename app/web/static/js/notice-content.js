const BULLET = /^[-*·⋅•◦○●▪▫]\s+(.+)$/u;
const NUMBERED = /^(\d{1,2})\)\s+(.+)$/u;
const HEADING = /^(?:[□■]\s*|[가나다라마바사아자차카타파하]\.\s+|\d{1,2}\.\s+(?!\d))/u;

function tableCells(line) {
  return /\s\|\s/u.test(line)
    ? line.split(/(?<=\s)\|(?=\s)/u).map((cell) => cell.trim())
    : [];
}

export function parseNoticeContent(content) {
  const lines = (content ?? "").split(/\r\n?|\n/u).map((line) => line.trim());
  const blocks = [];
  let paragraph = [];

  function flushParagraph() {
    if (paragraph.length) blocks.push({ kind: "paragraph", text: paragraph.join("\n") });
    paragraph = [];
  }

  for (let i = 0; i < lines.length;) {
    const line = lines[i];
    if (!line) {
      flushParagraph();
      i++;
      continue;
    }

    if (tableCells(line).length) {
      flushParagraph();
      const start = i;
      const rows = [];
      while (i < lines.length) {
        const cells = tableCells(lines[i]);
        if (!cells.length) break;
        rows.push(cells);
        i++;
      }
      if (rows.slice(1).some((row) => row.length === rows[0].length)) {
        blocks.push({ kind: "table", rows });
      } else {
        blocks.push({ kind: "paragraph", text: lines.slice(start, i).join("\n") });
      }
      continue;
    }

    const pattern = BULLET.test(line) ? BULLET : NUMBERED.test(line) ? NUMBERED : null;
    if (pattern) {
      flushParagraph();
      const entries = [];
      while (i < lines.length) {
        const match = pattern.exec(lines[i]);
        if (match) {
          entries.push({ number: match[2] ? Number(match[1]) : null, text: match.at(-1) });
        } else if (lines[i] || !pattern.test(lines[i + 1] ?? "")) {
          break;
        }
        i++;
      }
      blocks.push({ kind: "list", entries });
      continue;
    }

    if (line.startsWith("※") || (line.length <= 70 && HEADING.test(line))) {
      flushParagraph();
      blocks.push({ kind: line.startsWith("※") ? "note" : "heading", text: line });
    } else {
      paragraph.push(line);
    }
    i++;
  }
  flushParagraph();
  return blocks;
}

function appendText(node, text) {
  let offset = 0;
  for (const match of text.matchAll(/https?:\/\/[^\s<>"']+/giu)) {
    const value = match[0].replace(/[.,;]+$/u, "");
    if (!URL.canParse(value)) continue;
    const url = new URL(value);
    if (url.username || url.password) continue;
    node.append(text.slice(offset, match.index));
    const link = document.createElement("a");
    link.href = url.href;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = value;
    node.append(link);
    offset = match.index + value.length;
  }
  node.append(text.slice(offset));
}

function renderTable(rows) {
  const container = document.createElement("div");
  container.className = "notice-table-scroll";
  container.tabIndex = 0;
  container.setAttribute("role", "region");
  container.setAttribute("aria-label", "공지 표");
  const table = document.createElement("table");
  const header = table.createTHead().insertRow();
  for (const label of rows[0]) {
    const cell = document.createElement("th");
    cell.scope = "col";
    appendText(cell, label);
    header.append(cell);
  }
  const body = table.createTBody();
  for (const row of rows.slice(1)) {
    const record = body.insertRow();
    if (row.length === rows[0].length) {
      for (const value of row) appendText(record.insertCell(), value);
    } else {
      const cell = record.insertCell();
      cell.colSpan = rows[0].length;
      appendText(cell, row.join(" | "));
    }
  }
  container.append(table);
  return container;
}

export function renderNoticeContent(container, content) {
  const blocks = parseNoticeContent(content);
  const fragment = document.createDocumentFragment();
  if (!blocks.length) fragment.append("수집된 본문이 없습니다.");

  for (const block of blocks) {
    if (block.kind === "table") {
      fragment.append(renderTable(block.rows));
    } else if (block.kind === "list") {
      const ordered = block.entries[0].number !== null;
      const list = document.createElement(ordered ? "ol" : "ul");
      for (const entry of block.entries) {
        const item = document.createElement("li");
        if (ordered) item.value = entry.number;
        appendText(item, entry.text);
        list.append(item);
      }
      fragment.append(list);
    } else {
      const node = document.createElement(block.kind === "heading" ? "h4" : "p");
      if (block.kind === "note") node.className = "notice-note";
      appendText(node, block.text);
      fragment.append(node);
    }
  }

  container.replaceChildren(fragment);
}

// The API sends data, not markup. Rebuild only the permitted DOM elements.
const RICH_TAGS = new Set(
  "a b blockquote br caption div em figcaption figure h4 hr i img li ol p pre span strong table tbody td tfoot th thead tr u ul".split(" "),
);

function renderBlock(block) {
  if (typeof block === "string") return document.createTextNode(block);
  if (!block || !RICH_TAGS.has(block.tag)) return null;

  const element = document.createElement(block.tag);
  if (block.tag === "img" || block.tag === "a") {
    const candidate = block.tag === "img" ? block.src : block.href;
    if (typeof candidate !== "string" || !URL.canParse(candidate)) return null;
    const url = new URL(candidate);
    if (url.protocol !== "https:" || url.username || url.password) return null;
    if (block.tag === "img") {
      const school = url.hostname === "tukorea.ac.kr" || url.hostname.endsWith(".tukorea.ac.kr");
      if (!school || url.port) return null;
      element.src = url.href;
      element.alt = typeof block.alt === "string" ? block.alt : "";
      element.loading = "lazy";
      element.decoding = "async";
    } else {
      element.href = url.href;
      element.target = "_blank";
      element.rel = "noopener noreferrer";
    }
  }
  if (block.tag === "td" || block.tag === "th") {
    for (const key of ["colspan", "rowspan"]) {
      const value = block[key];
      if (Number.isInteger(value) && value >= 1 && value <= 50) element.setAttribute(key, value);
    }
  }
  if (Array.isArray(block.children)) {
    for (const child of block.children) {
      const rendered = renderBlock(child);
      if (rendered) element.append(rendered);
    }
  }
  if (block.tag !== "table") return element;

  const scroll = document.createElement("div");
  scroll.className = "notice-table-scroll";
  scroll.tabIndex = 0;
  scroll.setAttribute("role", "region");
  scroll.setAttribute("aria-label", "공지 표");
  scroll.append(element);
  return scroll;
}

export function renderNoticeBody(container, blocks, content) {
  const nodes = Array.isArray(blocks) ? blocks.map(renderBlock).filter(Boolean) : [];
  container.classList.toggle("content-rich", nodes.length > 0);
  if (nodes.length) container.replaceChildren(...nodes);
  else renderNoticeContent(container, content);
}
