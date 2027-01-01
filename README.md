# 🎉 MergeMeet 交友平台

[![Python](https://img.shields.io/badge/Python-3.13+-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.170-green.svg)](https://fastapi.tiangolo.com/)
[![Vue.js](https://img.shields.io/badge/Vue.js-3.5-brightgreen.svg)](https://vuejs.org/)
[![Vite](https://img.shields.io/badge/Vite-8.x-purple.svg)](https://vite.dev/)
[![Pinia](https://img.shields.io/badge/Pinia-4.x-yellow.svg)](https://pinia.vuejs.org/)
[![Node.js](https://img.shields.io/badge/Node.js-24+-green.svg)](https://nodejs.org/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-blue.svg)](https://www.postgresql.org/)
[![PostGIS](https://img.shields.io/badge/PostGIS-3.7-blue.svg)](https://postgis.net/)
[![Redis](https://img.shields.io/badge/Redis-8-red.svg)](https://redis.io/)
[![WebSocket](https://img.shields.io/badge/WebSocket-Real--time-orange.svg)](https://developer.mozilla.org/en-US/docs/Web/API/WebSockets_API)
[![Docker](https://img.shields.io/badge/Docker-Ready-blue.svg)](https://www.docker.com/)

交友平台 MVP - FastAPI + Vue 3 + PostgreSQL + PostGIS

* [Youtube Tutorial - Claude Code 寫 4 萬行交友軟體 配對演算法怎麼做](https://youtu.be/ebrpVisRAPQ)

**特色**：多維度配對推薦 ｜ 信任分數機制 ｜ 即時聊天 ｜ Claude Code 整合開發

## 📋 專案資訊

| 項目 | 說明 |
|------|------|
| **版本** | 1.0.0 MVP |
| **開發進度** | ✅ Week 1-6 已完成 |
| **代碼規模** | 純程式碼約 36,795 行（後端 7,775 + 前端 12,871 + 測試 16,149），含空行和註釋共 53,571 行 |

### 技術棧

| 層級 | 技術 | 版本 |
|------|------|------|
| **後端** | Python / FastAPI / SQLAlchemy 2.1 Async | 3.13+ |
| **前端** | Vue 3 / Composition API | 3.5.x |
| **路由** | Vue Router | 5.7.x |
| **狀態管理** | Pinia | 4.1.x |
| **建置工具** | Vite | 8.4.x |
| **UI 框架** | Naive UI | 2.45.x |
| **資料庫** | PostgreSQL + PostGIS | 17 / 3.7 |
| **快取** | Redis | 8.x |
| **即時通訊** | WebSocket | - |

## 📸 畫面截圖

> 畫面中的人物都是示範資料，頭像由程式產生。用下方的 [Docker 體驗版](#方式一docker-體驗版只需要-docker) 就能看到一樣的內容。

**探索**：一次認識一個人，先看共同興趣與自介，再決定要不要喜歡

![探索頁：候選人的照片、契合度、共同興趣與自介，底部是收回、跳過、喜歡按鈕](./docs/screenshots/discovery.png)

<table>
  <tr>
    <td width="50%"><b>誰喜歡我</b>：免費查看，回喜歡就立即配對</td>
    <td width="50%"><b>配對成功</b>：用共同興趣當開場話題</td>
  </tr>
  <tr>
    <td><img src="./docs/screenshots/likes-you.png" alt="誰喜歡我頁面：四張人物卡，標示共同興趣，可直接喜歡或跳過"></td>
    <td><img src="./docs/screenshots/match.png" alt="配對成功彈窗：顯示雙方共同興趣，可開始聊天或繼續探索"></td>
  </tr>
  <tr>
    <td><b>即時聊天</b>：WebSocket、圖片訊息、已讀回條</td>
    <td><b>管理後台</b>：系統統計、舉報、內容與照片審核</td>
  </tr>
  <tr>
    <td><img src="./docs/screenshots/chat.png" alt="聊天室：雙方訊息、時間與已讀狀態"></td>
    <td><img src="./docs/screenshots/admin-dashboard.png" alt="管理後台儀表板：用戶、配對、訊息統計與待處理舉報"></td>
  </tr>
</table>

**手機版**

<p>
  <img src="./docs/screenshots/mobile-discovery.png" alt="手機版探索頁" width="32%">
  <img src="./docs/screenshots/mobile-match.png" alt="手機版配對成功彈窗" width="32%">
  <img src="./docs/screenshots/mobile-chat.png" alt="手機版聊天室" width="32%">
</p>

## 🚀 快速開始

### 方式一：Docker 體驗版（只需要 Docker）

想先看看成品，不必安裝 Python 和 Node.js：

```bash
docker compose --profile demo up --build
```

啟動後打開 <http://localhost:8080>，用示範帳號登入：

| 身分 | Email | 密碼 | 入口 |
|------|-------|------|------|
| 示範帳號 | `demo@example.com` | `Demo1234` | <http://localhost:8080/login> |
| 管理員 | `admin@example.com` | `Admin1234` | <http://localhost:8080/admin/login> |

這個指令會依序執行資料庫 migration、建立示範資料、啟動後端，最後啟動前端（nginx 提供靜態檔，並把 `/api`、`/ws`、`/uploads` 轉給後端）。示範資料包含 30 個假用戶、5 個已經喜歡示範帳號的人，以及 2 段現成的對話（示範帳號已和 `user06@example.com`、`user07@example.com` 配對）；另外 30 個假用戶（`user01@example.com` ～ `user30@example.com`，密碼同為 `Demo1234`）可以用無痕視窗登入，自己和自己聊天。寄出的信件（驗證碼、重置密碼）在 Mailpit <http://localhost:8025> 查看。

- 換連接埠：`DEMO_PORT=9000 docker compose --profile demo up --build`
- 停止：`docker compose --profile demo down`；加上 `-v` 會連同資料庫與上傳的照片一起刪除
- 示範資料腳本可重複執行，已存在的帳號不會被更動

> ⚠️ **體驗版僅供本機使用。** 示範帳號的密碼是公開的，JWT 密鑰與資料庫密碼也都是開發預設值，
> 連接埠只綁在 `127.0.0.1`。請不要把它直接放到公開的網路上。
>
> 體驗版和下面的本機開發共用同一個資料庫（`mergemeet`）。如果你本機已有開發資料，示範帳號會加進同一個資料庫裡。
> 但**上傳的照片不共用**：體驗版存在 volume `uploads_data`，本機開發存在 `backend/uploads/`。
> 在其中一邊上傳的照片，另一邊會顯示成破圖。需要時可以手動複製過去：
> `docker cp backend/uploads/photos/. mergemeet_backend:/data/uploads/photos/`

### 方式二：本機開發

#### 前置需求

- Docker & Docker Compose
- Python 3.13+
- Node.js 24.15+（建議 24.24，`frontend/.nvmrc` 已指定，可直接 `nvm use`）

### 手動設置

#### 1. 啟動基礎服務

```bash
docker compose up -d
```

啟動 PostgreSQL、Redis 和 Mailpit

> 開發環境使用預設密碼，可直接啟動。正式環境請複製根目錄 `.env.example` 為 `.env` 並設定安全密碼（會覆寫 docker-compose.yml 中的預設值）。

#### 2. 設置後端

```bash
cd backend

# 建立虛擬環境
python3 -m venv venv
source venv/bin/activate

# 安裝依賴
pip install -r requirements.txt        # 執行所需
pip install -r requirements-test.txt   # 測試（pytest、httpx、faker）
pip install -r requirements-dev.txt    # 開發工具（Ruff, pre-commit）

# 安裝 Git pre-commit hooks（首次設置）
pre-commit install

# 複製環境變數（已預設開發環境密碼 mergemeet123）
cp .env.example .env

# 執行資料庫遷移（建立表結構）
alembic upgrade head

# 初始化興趣標籤（新環境首次設置時執行）
python scripts/init_interest_tags.py

# 啟動後端
uvicorn app.main:app --reload
```

#### 3. 設置前端

```bash
cd frontend

# 安裝依賴
npm install

# 啟動前端
npm run dev
```

#### 4. 訪問應用

- 前端: http://localhost:5173
- 後端: http://localhost:8000

## 🧪 測試

```bash
cd backend && pytest -v --cov=app    # 後端測試
cd frontend && npm run test          # 前端測試
```

- 後端測試: 887 個（覆蓋率約 68%，目標 >80%）
- 前端測試: 191 個（Vitest）

## 📊 專案結構

```text
mergemeet/
├── backend/                  # 後端 FastAPI 應用
│   ├── app/
│   │   ├── api/              # API 路由
│   │   ├── core/             # 核心配置 (config, security, database)
│   │   ├── middleware/       # 中介層 (安全標頭、最後活躍時間)
│   │   ├── models/           # SQLAlchemy 模型
│   │   ├── schemas/          # Pydantic Schemas
│   │   ├── services/         # 業務邏輯
│   │   ├── websocket/        # WebSocket 管理
│   │   └── main.py           # 主應用
│   ├── alembic/              # 資料庫遷移
│   ├── tests/                # pytest 測試
│   ├── uploads/              # 檔案上傳
│   ├── scripts/              # 初始化腳本（興趣標籤、示範資料）
│   └── Dockerfile            # 後端映像
│
├── frontend/                 # 前端 Vue 3 應用
│   └── src/
│       ├── views/            # 頁面組件
│       ├── components/       # 共用組件
│       ├── assets/           # 靜態資源
│       ├── stores/           # Pinia Stores
│       ├── composables/      # Vue Composables
│       ├── api/              # API 客戶端
│       ├── utils/            # 工具函數
│       └── router/           # Vue Router
│
├── docs/                     # 專案文檔
└── docker-compose.yml        # 基礎設施；加上 --profile demo 可啟動整套體驗版
```

## 🔧 開發工具

| 工具 | 網址 | 說明 |
|------|------|------|
| API 文檔 (Swagger) | http://localhost:8000/docs | REST API 互動式文檔 |
| Mailpit | http://localhost:8025 | Email 測試工具（查看驗證碼、密碼重置連結等） |
| 管理後台 | http://localhost:5173/admin/login | 管理員登入入口（帳號設置見[管理員設置指南](./docs/管理員設置指南.md)） |

**pgAdmin（資料庫管理）**：預設未啟用，需在 `docker-compose.yml` 中取消 pgadmin 服務的註解後執行 `docker compose up -d`

### 程式碼品質工具

commit 時會透過 pre-commit 自動執行以下檢查：

| 工具 | 範圍 | 功能 |
|------|------|------|
| [Ruff](https://docs.astral.sh/ruff/) | 後端 | Python linter + formatter（取代 flake8/black/isort） |
| [ESLint](https://eslint.org/) | 前端 | Vue/JS 程式碼品質檢查 |
| [Prettier](https://prettier.io/) | 前端 | 程式碼格式化 |

```bash
# 手動執行全部檢查
pre-commit run --all-files

# 單獨執行
ruff check backend/             # 後端 lint
ruff format backend/             # 後端 format
cd frontend && npx eslint src/   # 前端 lint
cd frontend && npx prettier --write src/  # 前端 format
```

## 🤖 AI 輔助開發

本專案使用 [Claude Code](https://claude.ai/code) 進行開發，提供以下 Skills：

| Skill | 用途 |
|-------|------|
| [`mergemeet-quickstart`](.claude/skills/mergemeet-quickstart/) | 開發環境設置與故障排除 |
| [`backend-dev-fastapi`](.claude/skills/backend-dev-fastapi/) | 後端開發模式（FastAPI + SQLAlchemy） |
| [`frontend-dev-vue3`](.claude/skills/frontend-dev-vue3/) | 前端開發模式（Vue 3 + Pinia） |
| [`api-routing-standards`](.claude/skills/api-routing-standards/) | API 路由規範（禁止尾隨斜線） |
| [`project-audit`](.claude/skills/project-audit/) | 專案健康檢查 |

> 詳見 [CLAUDE.md](./CLAUDE.md)

## 📝 核心功能

| 模組 | 功能 |
|------|------|
| **認證系統** | 註冊、登入、Email 驗證、密碼重置、JWT Token |
| **個人檔案** | 資料管理、照片上傳（6張）、興趣標籤、地理位置 |
| **探索配對** | 一次認識一個人的檔案式瀏覽、標示共同興趣、按鈕與鍵盤快捷鍵操作、5 維度配對演算法、誰喜歡我、撤銷跳過、空池一鍵放寬 |
| **即時聊天** | WebSocket、圖片訊息、已讀回條、打字指示器 |
| **安全功能** | 封鎖、舉報、內容審核、信任分數系統 |
| **管理後台** | 統計儀表板、舉報管理、用戶管理 |
| **通知系統** | 通知中心、未讀計數、即時推送 |

→ [功能清單詳細文檔](./docs/FEATURES.md)

## 🧠 技術特色

### 配對演算法

5 維度加權評分配對系統，綜合評估興趣匹配（50%）、地理距離（20%）、活躍度（20%）、檔案完整度（5%）和信任分數（5%），為用戶推薦最適合的對象。

MVP 階段採用可解釋的規則式評分（rule-based scoring）——權重透明、可調參、可單元測試，避免無行為資料時導入 ML 的冷啟動問題；待累積足夠互動資料後，可演進為學習式排序。

| 維度 | 權重 | 說明 |
|------|------|------|
| 興趣匹配 | 50% | 每個共同興趣 10 分，最高 50 分 |
| 地理距離 | 20% | 使用 PostGIS 計算，越近分數越高 |
| 活躍度 | 20% | 根據最後上線時間評分 |
| 檔案完整度 | 5% | 照片數量 + 自我介紹 |
| 信任分數 | 5% | 用戶信譽評分 |

→ [配對演算法詳細文檔](./docs/MATCHING_ALGORITHM.md)

### 信任分數系統

自動追蹤用戶行為的信譽機制，獎勵正向互動、限制違規用戶，確保平台健康安全。

- **正向行為加分**：Email 驗證 +5、被喜歡 +1、配對成功 +2
- **負向行為扣分**：舉報確認 -10、違規內容 -3、被封鎖 -2
- **自動限制**：低信任用戶（< 20 分）每日訊息上限 20 則，配對曝光降低

→ [信任分數系統詳細文檔](./docs/TRUST_SCORE_SYSTEM.md)

## 📚 文檔

### 核心系統

| 文檔 | 說明 |
|------|------|
| [技術架構](./docs/ARCHITECTURE.md) | 系統架構、資料庫設計、API 設計 |
| [安全機制](./docs/SECURITY.md) | 認證授權、資料保護、安全措施 |

### 功能與開發

| 文檔 | 說明 |
|------|------|
| [游標分頁](./docs/CURSOR_PAGINATION.md) | 分頁實作方式 |
| [測試指南](./docs/testing/TESTING_GUIDE.md) | 測試策略與執行方式 |
| [管理員設置指南](./docs/管理員設置指南.md) | 管理員帳號配置 |

## 📌 相關連結

- [FastAPI](https://fastapi.tiangolo.com/)
- [Vue 3](https://vuejs.org/)
- [Pinia](https://pinia.vuejs.org/)
- [SQLAlchemy](https://www.sqlalchemy.org/)

## 📄 授權

本專案為學習與開發用途

## Donation

文章都是我自己研究內化後原創，如果有幫助到您，也想鼓勵我的話，歡迎請我喝一杯咖啡 :laughing:

綠界科技ECPAY ( 不需註冊會員 )

![alt tag](https://payment.ecpay.com.tw/Upload/QRCode/201906/QRCode_672351b8-5ab3-42dd-9c7c-c24c3e6a10a0.png)

[贊助者付款](http://bit.ly/2F7Jrha)

歐付寶 ( 需註冊會員 )

![alt tag](https://i.imgur.com/LRct9xa.png)

[贊助者付款](https://payment.opay.tw/Broadcaster/Donate/9E47FDEF85ABE383A0F5FC6A218606F8)

## 贊助名單

[贊助名單](https://github.com/twtrubiks/Thank-you-for-donate)
