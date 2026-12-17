# SOX iPhone 대시보드 (PWA) — 설치 가이드

매일 아침 7시(KST)에 `sox_master.py`가 자동 실행되어 보고서를 만들고,
아이폰 홈 화면에 추가한 앱에서 **오늘 결과 보기** + **딥시크 대화**를 할 수 있습니다.

```
[매일 07:00 KST] GitHub Actions (cron 22:00 UTC)
      └─ sox_master.py 실행
           ├─ docs/latest.json    (앱 대시보드 데이터)
           ├─ docs/report.txt     (코드 전체 출력)
           └─ sox_log.csv         (누적 로그)
      ▼
GitHub Pages (docs/) ── PWA
      ├─ 🏠 홈: "오늘 결과 보기" → latest.json 렌더링
      ├─ 📊 리포트: report.txt 전체
      └─ 💬 대화: Cloudflare Worker → DeepSeek (프레임워크 + 오늘 데이터 주입)
```

## 1) GitHub 저장소 만들기

1. github.com → **New repository** → 이름 예: `sox-app` → **Public** (무료 Pages는 public 권장)
2. 아래 파일들을 그대로 올립니다 (Add file → Upload files 또는 git push):

```
sox_master.py
requirements.txt
.github/workflows/daily.yml
docs/index.html
docs/manifest.json
docs/sw.js
docs/icon-192.png
docs/icon-512.png
docs/memory.md
cloudflare/worker.js      (참고용 — Worker에 붙여넣을 코드)
```

3. **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `DEEPSEEK_API_KEY`
   - Secret: 본인의 DeepSeek API 키

4. **Actions** 탭 → `SOX daily report` → **Run workflow** 로 1회 수동 실행해서 동작 확인

## 2) GitHub Pages 켜기

**Settings → Pages**
- Source: **Deploy from a branch**
- Branch: `main` / folder: `/docs` → Save

몇 분 뒤 `https://<아이디>.github.io/sox-app/` 에서 앱이 열립니다.

## 3) Cloudflare Worker (채팅 프록시)

1. dash.cloudflare.com → **Workers & Pages** → **Create** → **Worker** → 이름 예: `sox-chat` → Deploy
2. **Edit code** → `cloudflare/worker.js` 내용을 붙여넣기 → Deploy
3. **Settings → Variables and Secrets** → **Add secret**
   - Name: `DEEPSEEK_API_KEY` / Value: DeepSeek API 키
4. Worker URL 확인 (예: `https://sox-chat.<계정>.workers.dev`)

## 4) 아이폰에 설치

1. Safari에서 `https://<아이디>.github.io/sox-app/` 열기
2. **공유(↑) → 홈 화면에 추가** → 이름 확인 → 추가
3. 홈 화면 아이콘으로 열기 (전체화면 앱처럼 동작)
4. 💬 대화 탭 상단 입력칸에 **Worker URL** 붙여넣고 **저장**

## 5) 사용

- 🏠 홈: **📊 오늘 결과 보기** 버튼
- 🏠 홈: **⚡ 지금 새로고침** — GitHub Actions를 즉시 실행해서 지금 시각 데이터로 다시 계산 (1~3분)
- 📊 리포트: **🔄 리포트 불러오기** (코드 전체 출력)
- 💬 대화: 질문 입력 → 딥시크가 `memory.md`(우리 프레임워크) + 오늘 데이터를 근거로 답변

## 6) ⚡ 지금 새로고침 기능 켜기 (선택)

앱의 ⚡ 버튼이 GitHub Actions를 즉시 깨우도록, Worker에 GitHub 토큰을 넣습니다.

1. **GitHub 토큰 만들기**
   - github.com → 오른쪽 위 프로필 → **Settings** → 맨 아래 **Developer settings**
   - **Personal access tokens → Fine-grained tokens** → **Generate new token**
   - Repository access: **Only select repositories** → `sox-app`
   - Permissions → Repository permissions → **Actions: Read and write** (나머지는 그대로)
   - **Generate token** → 나오는 토큰을 **복사** (다시 못 봅니다!)
2. **Cloudflare Worker에 변수 추가**
   - Worker → **Settings** → **Variables and Secrets** → **Add**
   - `GITHUB_TOKEN` (Type: **Secret**) = 방금 만든 토큰
   - `GITHUB_OWNER` (Text) = 본인 GitHub 아이디
   - `GITHUB_REPO` (Text) = `sox-app`
   - (선택) `GITHUB_WORKFLOW` = `daily.yml`, `GITHUB_BRANCH` = `main`
3. **Worker 코드 교체** — `cloudflare/worker.js`의 새 코드를 Worker **Edit code**에 붙여넣고 **Deploy**
4. **GitHub 파일 교체** — `sox_master.py`(generatedAt 추가)와 `docs/index.html`(⚡ 버튼)을 새 파일로 업로드

이제 앱 홈에서 **⚡ 지금 새로고침**을 누르면 1~3분 뒤 새 결과로 바뀝니다.
(하루에 몇 번씩 누르면 Actions 무료 시간을 쓰니 적당히 쓰세요.)

## 참고

- GitHub Actions cron은 몇 분 지연될 수 있습니다 (07:00~07:20 KST).
- 주말/미국 휴장일에는 데이터가 그대로(전일 종가 기준)입니다.
- Actions에서 실행할 때 데이터 캐시(`sox_daily_v21/`)는 매번 새로 받습니다 (gitignore 처리).
- `memory.md`를 수정하면 앱의 대화에 바로 반영됩니다 (Worker가 아니라 앱이 보내는 방식).
