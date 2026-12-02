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
