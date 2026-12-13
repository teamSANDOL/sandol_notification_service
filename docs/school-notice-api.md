# 공지사항 API

기본 경로는 `/notification`이다. [개발 화면](https://sandol-notice.quanect.kr/notification/)

| 메서드와 경로 | 용도 |
|---|---|
| `GET /health` | 프로세스 상태. 응답은 `{"status":"ok"}` |
| `GET /notices` | 저장된 공지 목록. 최신 등록일 순으로 반환 |
| `GET /notices/{seq}` | 공지 상세. `seq`는 `bbs_artcl_seq`이며 본문이 없으면 `content`는 null. `body_blocks`는 HTML에서 추출한 본문 구조이며 기존 텍스트 공지에는 null |
| `GET /notices/{seq}/attachments` | 저장된 공지의 첨부 목록. `orginl_nm`, `down_path` 포함 |
| `GET /sites` | 사이트·게시판 목록과 각각의 공지 건수 |
| `POST /notices/refresh` | 개발 화면에서 수동 갱신. 학교 공식 API에서 최근 공지를 가져와 병합 |
| `GET /` | 개발 화면. 목록에서 공지를 선택하면 상세 모달이 열리고, 첨부는 모달의 버튼에서 별도로 요청 |

## 목록 조회

`q`는 제목·본문 검색어이고 최대 100자다. `site_id`와 `bbs_setup_seq`로 학과·게시판을 고른다. `date_from`과 `date_to`는 양끝을 포함하는 등록일 범위이며 형식은 `YYYY-MM-DD`다. 시작일이 종료일보다 늦으면 HTTP 422를 반환한다. `after`는 지정한 글 번호보다 큰 공지만 반환한다.

`limit`은 1~200이며 기본값은 20, `offset`의 기본값은 0이다. 응답은 `total`, `limit`, `offset`, `items`를 담는다. 각 항목에는 글 번호, 학과·게시판, 제목, 작성자, 등록일과 본문 요약 `snippet`이 들어간다.

```sh
curl 'https://sandol-notice.quanect.kr/notification/notices?site_id=ce&limit=5'
curl 'https://sandol-notice.quanect.kr/notification/notices/155434'
```

## 갱신과 실패 응답

- 수동 갱신의 `status`는 `refreshed`, `cached`, `blocked`, `unavailable` 중 하나다. 모든 검색 조건이 Redis의 180초 갱신 결과를 공유한다. 최초 화면 진입과 페이지 이동은 저장된 목록만 읽는다.
- 상세에서 글 번호가 없으면 HTTP 404를 반환한다. 첨부는 설정에 따라 캐시하며 기본 TTL은 3,600초다. 캐시 미스의 학교 호출은 분당 20회로 제한한다. 학교 API 키가 없거나 호출이 차단되면 HTTP 503, 그 밖의 학교 API 오류는 HTTP 502를 반환한다.
- 개발 화면과 수동 갱신은 `DEVELOPMENT_FRONTEND_MODE=1`인 환경에서 사용할 수 있다. 자동 수집은 `NOTICE_POLLING_ENABLED`로 제어하며 학교 공식 API 호출에는 허용 IP와 키가 필요하다.

## HTML 본문 구조

학교 API의 `format=html` 응답 한 건에서 검색용 `content`와 화면용 `body_blocks`를 만든다. `body_blocks`는 문자열과 `{tag, children}` 요소의 배열이다. 링크는 `href`, 이미지는 `src`와 `alt`, 표의 병합 셀에는 `rowspan`과 `colspan`이 붙을 수 있다. 학교 상대 이미지 경로는 공식 HTTPS 주소로 만들며 외부 호스트의 이미지는 제거한다. 이전 텍스트 공지는 기존 파서로 표시한다.
