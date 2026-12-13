# sandol_notification_service

## 프로젝트 개요

| 항목 | 내용 |
| --- | --- |
| 목적 | 학교 공식 API 기반 공지 수집·저장·조회 및 신규 공지 이벤트 발행 |
| 대체 대상 | 기존 크롤러 `sandol_notice_notification` |
| 구성 | FastAPI, PostgreSQL, Redis |
| 저장 | `bbs_artcl_seq` 기준 중복 방지, 본문이 비어 있는 기존 글 보완 |
| 자동 수집 | 기본 300초 간격, 당일(KST) 공지 본문 조회 |
| 수동 백필 | `python -m app.backfill --days 14`, `--days` 범위 0–29, 학교 API 1회 호출 |

## 서비스 API

| 메서드 및 경로 | 용도 | 주요 인자·동작 |
| --- | --- | --- |
| `GET /notification/notices` | 공지 목록 | `q` 제목·본문 검색, `site_id` 학과, `bbs_setup_seq` 게시판, `date_from`·`date_to` 등록일 범위(양끝 포함), `after`보다 큰 글 번호, `limit` 1–200, `offset`. 최신순 목록과 `total` 반환 |
| `POST /notification/notices/refresh` | 개발용 조회 갱신 | 조회 버튼에서 최근 29일 공지를 병합, Redis TTL 180초를 모든 검색 조건과 프로세스에서 공유 |
| `GET /notification/notices/{seq}` | 공지 상세 | 텍스트 본문 포함, 미등록 글 `404` |
| `GET /notification/notices/{seq}/attachments` | 첨부 목록 | DB에 저장된 글만 조회, Redis 캐시, `https://www.tukorea.ac.kr` 링크만 반환 |
| `GET /notification/sites` | 학과·게시판 목록 | 학과 및 게시판별 공지 수 |
| `GET /notification/health` | 프로세스 상태 | 외부 연결 없이 `{"status":"ok"}` 반환 |
| `GET /notification/` | 개발용 조회 화면 | `DEVELOPMENT_FRONTEND_MODE=1`에서만 제공 |
| `GET /notification/docs`, `GET /notification/openapi.json` | Swagger UI 및 OpenAPI 명세 | `API_DOCS_ENABLED=1`에서만 제공 |
| `GET /` | 기본 응답 | `"hello, world!"` |

## 학교 공식 API

| 메서드 및 경로 | 용도 | 호출 인자 |
| --- | --- | --- |
| `GET /v1/notices` | 공지 목록 조회 | `date` |
| `GET /v1/notices/contents` | 본문 포함 공지 조회, 폴러와 백필에서 사용 | `date`, `format=html` |
| `GET /v1/notices/{seq}/attachments` | 공지 첨부 목록 조회 | 공지 글 번호 `seq` |

## 학교 API 주의사항

| 항목 | 규칙 |
| --- | --- |
| 호출 위치 | 학교에서 허용한 IP의 배포 환경 |
| API 키 | 서버 `.env`에만 저장, `X-API-Key` 헤더로 전달, 코드·문서·커밋·채팅에 원문 기재 금지 |
| 확인용 요청 | 엔드포인트당 1회 |
| `401`·`403`·`429` | 해당 응답 재시도 금지, 폴러 중단, 첨부 조회의 학교 API 호출 10분 차단 |
| 첨부 호출 제한 | 캐시 누락 시 학교 API 요청 분당 최대 20회 |
| 학과 필터 | 학교 API에서 전체 사이트 공지 수신, 서비스 조회 시 `site_id`로 필터링. `ce` 컴퓨터공학부, `ceb` 생명화학공학과 |
| 폴링 활성화 전 | [학교 서버 접근 현황](../tuk_sandol_team/docs/operations/school-server-access.md)에 이 서비스 등록 필요 |

## 이벤트와 미구현 항목

| 항목 | 상태 |
| --- | --- |
| 신규 공지 이벤트 | Redis Pub/Sub `notice.new`, 신규 저장 글마다 본문 제외 JSON 발행 |
| 누락 공지 재조회 | 구독 중단 중 Pub/Sub 메시지 유실. 소비자가 마지막 `bbs_artcl_seq`를 저장하고 `GET /notification/notices?after=<seq>`로 재조회하는 방식 |
| 발행 방식 | 현재 Redis Pub/Sub 유지. 카카오 봇 연동 방식과 기존 AMQP 사용 여부 결정 후 Redis Streams·`sandol_amqp` 검토 |
| 한돌 앱 푸시 | 기존 `handol-bff`는 RabbitMQ 공지 이벤트를 소비해 FCM 발송. 새 서비스와의 이벤트 연동 미구현 |
| 알림 대상 | 학과 허용 목록과 발행 전 필터, 사용자별 구독, 카카오 봇 연동 미구현 |
| 기숙사 공지 | 학교 공식 API 내 별도 게시판 여부 미확인 |
| 수집 공백 보완 | 자동 폴러는 당일만 조회, 중단 기간 공지는 수동 백필 |
| 본문 형식 | 검색용 텍스트와 허용 요소로 구성한 본문 구조 저장 |
| DB 스키마 | `create_all`로 초기 생성하고 기존 DB에는 `body_blocks` 컬럼을 한 번 추가한다. 개발 DB의 `content`, `ix_notices_rgsde`는 수동 추가 |

## 개발 서버와 테스트

| 항목 | 구성·상태 |
| --- | --- |
| 개발용 화면 | [개발용 공지 조회](https://sandol-notice.quanect.kr/notification/), 공개·미인증, 민감 기능 추가 금지, `API_DOCS_ENABLED=0` |
| 개발 서버 폴링 | `NOTICE_POLLING_ENABLED=0`, 초기 데이터는 `python -m app.backfill --days 14`로 적재. 화면을 열 때는 저장된 공지만 조회하고 조회 버튼에서 수동 갱신 |
| 단위 테스트 | `uv run pytest`, 학교 API는 `httpx.MockTransport`와 `tests/fixtures`로 대체, `tests/conftest.py`에서 `SCHOOL_API_KEY` 비활성화 |
| 통합 테스트 | 서버 `notification_test` DB·Redis 1번 DB, `TEST_DATABASE_URL`·`TEST_REDIS_URL` 설정 필요. 테스트 중 대상 DB의 `notices` 테이블 데이터 삭제 |

## 코드 위치

| 경로 | 역할 |
| --- | --- |
| `app/main.py`, `app/config.py` | 앱 생성, 폴러 시작, 환경 설정 |
| `app/school_api.py`, `app/notices.py`, `app/backfill.py` | 학교 API 호출, 폴링·저장·이벤트 발행, 수동 백필 |
| `app/queries.py`, `app/attachments.py`, `app/routers/notices.py` | 조회 쿼리, 첨부 캐시·호출 제한, 공지 API |
| `app/routers/web.py`, `app/web/` | 개발용 화면, 템플릿, 정적 파일 |
