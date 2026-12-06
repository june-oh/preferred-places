# 저장 장소 우선 검색

매일 한국시간 05:23에 GitHub Actions가 세 공유 목록을 조회합니다. 실행 시각은 GitHub 상황에 따라 늦어질 수 있습니다. 세 곳의 조회가 모두 끝나면 네이버 장소 ID로 중복을 제거하고 변경분을 반영합니다. 수집 실패 시 직전 공개본을 유지합니다. 마지막 확인 시점은 [실행 기록](https://github.com/june-oh/preferred-places/actions/workflows/sync.yml)에서 확인할 수 있습니다.

## 로컬 에이전트

`skill/preferred-places` 폴더를 사용 중인 에이전트의 개인 skills 디렉터리에 복사하고 새 세션을 엽니다. Python 3 표준 라이브러리로 최신 공개 파일을 검색합니다.

```sh
python skill/preferred-places/search.py 강남구 카페
```

## ChatGPT · Claude · Gemini 웹

프로젝트나 Gem 지침에 다음 문구를 추가하세요.

> 한국에서 방문할 곳을 물으면 먼저 https://raw.githubusercontent.com/june-oh/preferred-places/main/data/places.md 를 열어 지역·업종에 맞는 저장 후보를 고른다. 충분하면 저장 장소로 추천하고 부족한 수만 웹에서 보충한다. 새 장소도 요청하면 함께 제시한다. 후보마다 ‘내 저장 장소’ 또는 ‘새로 찾은 장소’와 지도 링크를 붙인다. 영업시간이나 역에서의 거리는 필요할 때 확인한다. 목록을 일부만 읽었거나 열지 못했다면 그 사실을 밝힌다.

연결 확인용 질문은 “웹에서 다른 곳을 찾지 말고 저장 장소 중 한 곳의 이름과 지도 링크를 알려줘”입니다. [공개 목록](data/places.md)과 비교해 확인하세요. URL 열람이 제한된 환경에는 파일을 직접 첨부할 수 있습니다. 첨부본은 재첨부 시점에 갱신됩니다.

## 수집 설정

저장소 Actions secret `PLACE_SOURCE_IDS`에 네이버 공유 폴더 식별자 3개를 공백으로 구분해 설정합니다. 이 값과 원본 API 응답은 커밋하지 않습니다. 공개 데이터는 장소명, 행정지역, 업종, 장소 링크만 제공합니다. 네이버 지도 웹의 내부 조회 경로가 바뀌면 수집기를 수정해야 합니다.
