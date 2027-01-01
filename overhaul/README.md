# 블로그 전면 개편본 (2027-01)

- `posts/{글ID}.html` 46편: 남기는 글의 새 본문. 첫 줄이 새 제목.
  - 15편은 겹치는 글 27편의 내용을 합친 글(새 도입부, 소제목 재배열, 참고 자료 합침).
  - 전체 공통: 스톡 사진 제거, 공개돼 있던 작업 메모 제거(540·449·475), 출처 없는 "독자 경험담" 인용 제거,
    본문에 남은 마크다운 기호 정리, 문단 속 굵은 글씨 걷어냄, "~하십시오" → "~하세요",
    "함께 읽으면 좋은 글"을 남는 글로만 다시 구성.
  - 운영자 실제 경험(experiences.md)에서 온 1인칭 문장은 그대로 둠. 새로 지어낸 경험은 없음.
- `merge_map.json`: 합쳐서 없앨 글 ID → 남긴 글 ID (27건).

## 서버 반영 순서

```bash
cd ~/slow7-wp/slow7-bot && git pull
.venv/bin/python -m scripts.apply_overhaul            # 검사만
.venv/bin/python -m scripts.apply_overhaul --apply    # 반영 (모션그래픽 생성·업로드 포함, 몇 분 걸림)

# 합친 글의 옛 주소 → 남긴 글 301 (플러그인 파일 다시 복사)
docker cp server/mu-plugins/slow7-merged-redirects.php slow7_wp:/var/www/html/wp-content/mu-plugins/
docker exec slow7_wp chown www-data:www-data /var/www/html/wp-content/mu-plugins/slow7-merged-redirects.php
```

되돌리기: 워드프레스 글마다 "리비전"에 이전 본문이 남아 있다. 합친 글은 상태만 draft 이므로 다시 공개하면 된다.
