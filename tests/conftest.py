import os

# 테스트가 .env 의 키로 학교 API 를 실제 호출하지 않게 막는다.
os.environ["SCHOOL_API_KEY"] = ""
