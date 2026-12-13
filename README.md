# sandol_notification_service

sandol_notice_notification 서비스를 대체하는 서비스다. 학교에서 공식 제공하는 API를 사용한다.

## 실행

`.env.example`을 `.env`로 복사하고 PostgreSQL 비밀번호와 `DATABASE_URL`의 비밀번호를 같은 값으로 바꾼다. Docker Compose가 FastAPI, PostgreSQL, Redis를 실행한다.

```bash
cp .env.example .env
docker compose up --build
```

`http://localhost:8000/`은 JSON 문자열 `"hello, world!"`를 반환한다. PostgreSQL 데이터는 Docker volume에 저장하고 Redis 데이터는 재시작 시 삭제한다.

로컬에서 실행할 때는 `DATABASE_URL`과 `REDIS_URL`의 host를 `localhost`로 설정하고 PostgreSQL과 Redis를 별도로 실행한다. `uv sync` 후 `uv run uvicorn app.main:app --reload`로 서버를 실행한다.

## 공지사항 알림

`SCHOOL_API_KEY`가 설정돼 있으면 서버 시작 시 `NOTICE_POLL_INTERVAL_SECONDS`(기본 300초)마다 학교 API `GET /v1/notices/contents?format=html`를 호출한다. 처음 보는 `bbs_artcl_seq`만 `notices` 테이블에 저장하고, 새 글마다 Redis 채널 `notice.new`에 본문을 뺀 JSON을 발행한다.

학교 API는 허용된 IP에서만 응답한다. 배포 환경에 학교가 제공한 주소를 SCHOOL_API_BASE_URL로 설정한다. 401, 403, 429를 받으면 학교 가이드에 따라 폴링을 멈추고 서비스를 다시 시작해야 재개한다. API 키는 `.env`에만 두고 저장소에 올리지 않는다.

## API

모든 경로는 `/notification` 아래에 있다. 학교 API에는 학과 필터가 없어서 전체 사이트 글을 저장하고 이 서비스가 거른다.

| 경로 | 내용 |
|---|---|
| `GET /notices` | 목록. `q`(제목, 본문), `site_id`(학과), `bbs_setup_seq`(게시판), `date_from`, `date_to`(당일 포함), `after`, `limit`(1-200), `offset`. 응답은 `total`과 `items`(요약 `snippet` 포함) |
| `POST /notices/refresh` | 개발 화면의 수동 갱신. 학교 공식 API의 최근 29일 공지를 병합하고 3분간 재사용 |
| `GET /notices/{seq}` | 본문 포함 상세 |
| `GET /notices/{seq}/attachments` | 첨부 목록. 조회 시 학교 API를 부르고 Redis에 cache. 분당 20회 상한, 401, 403, 429 뒤에는 10분간 호출 중단 |
| `GET /sites` | 학과별, 게시판별 글 수 |
| `GET /health` | 프로세스 생존 |

사용 예와 응답은 [공지사항 API 문서](docs/school-notice-api.md)에 정리했다.

## 개발용 프론트엔드

`DEVELOPMENT_FRONTEND_MODE=1`이면 `/notification/`에서 검색, 학과, 게시판, 기간 필터, 상세와 첨부 확인 화면을 제공한다. 조회 버튼은 학교 API를 갱신한 뒤 저장된 공지에 필터를 적용한다. Redis의 3분 갱신 상태를 학과·게시판·날짜 조건과 무관하게 공유한다. 페이지를 열거나 페이지 번호를 바꿀 때는 저장된 공지를 읽는다. 학교 API가 401, 403, 429를 반환하면 수동 갱신을 중단하고 기존 목록을 표시한다. 목록에서 공지를 선택하면 상세 모달이 열리며 HTML에서 추출한 문단, 제목, 목록, 표, 링크와 학교 이미지를 표시한다. 기존 텍스트 공지에도 동일한 상세 화면을 제공한다. 표에서 열이 맞지 않는 행은 원래 텍스트로 읽을 수 있다.

## 백필

DB에 쌓이기 전의 글(최대 29일)은 학교 API를 한 번만 호출해 채운다.

```bash
python -m app.backfill --days 14
```

## 테스트

`uv run pytest`는 DB 없이 도는 테스트만 실행한다. PostgreSQL과 Redis가 있으면 `TEST_DATABASE_URL`, `TEST_REDIS_URL`을 지정해 통합 테스트까지 실행한다. 대상 DB의 `notices` 테이블을 비우므로 테스트 전용 DB를 쓴다.
