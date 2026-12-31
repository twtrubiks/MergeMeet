# MergeMeet 安全策略文檔

## 認證與授權

### 雙重認證機制（HttpOnly Cookie + Bearer Token）

MergeMeet 支援兩種認證方式，優先使用 HttpOnly Cookie 提供更高安全性。

**主要認證方式：HttpOnly Cookie（推薦）**
- Access Token: 30 分鐘有效期（預設，可透過環境變數調整）
- Refresh Token: 30 天有效期
- 存儲位置: HttpOnly Cookie（防止 XSS 攻擊）
- 傳輸方式: 瀏覽器自動攜帶 Cookie + CSRF Token Header
- CSRF 防護: Double Submit Cookie Pattern

**備用認證方式：Bearer Token**
- 存儲位置: localStorage（僅 Access Token；Refresh Token 僅存於 HttpOnly Cookie，前端不持久化，避免 XSS 竊取長效憑證）
- 傳輸方式: HTTP Authorization Header (`Bearer <token>`)
- CSRF 防護: 不需要（Token 本身即防護）

**Token 刷新（靜默續期）：**
- 前端以 Cookie 中的 Refresh Token 呼叫 `/api/auth/refresh`（此端點不要求 CSRF Header）
- 觸發時機：API 回 401 時（axios 攔截器）與進入需認證路由時（router guard），共用刷新 Mutex 避免 Token Rotation 競態
- Refresh Token 每次刷新即輪換，舊 Token 加入黑名單

**Cookie 的 Secure 旗標（`COOKIE_SECURE`）：**
- 未設定時依環境決定：`ENVIRONMENT=production` 為 `true`（Cookie 只經 HTTPS 傳送），其餘為 `false`
- `ENVIRONMENT=production` 又明確設成 `false` 時，後端拒絕啟動——認證 Cookie 若能經 HTTP 明文傳送，同網段即可竊取登入狀態
- 本機以 `http://localhost` 開發時請維持不設定

**技術實現位置：**
- Cookie 工具: `backend/app/core/cookie_utils.py`
- CSRF 驗證: `backend/app/core/dependencies.py`（`get_current_user`）
- 前端整合: `frontend/src/stores/user.js`

**JWT Token Payload：**
| 欄位 | 說明 | 範例 |
|------|------|------|
| `sub` | 用戶 ID | `"958dfaec-93a2-4988-a45a-aea93f9d2df6"` |
| `email` | 用戶 Email | `"user@example.com"` |
| `email_verified` | Email 驗證狀態 | `true` |
| `is_admin` | 管理員權限（僅管理員登入時包含） | `true` |
| `iat` | Token 簽發時間（用於全局失效檢查） | `1766576000` |
| `exp` | Token 過期時間（iat + 30 分鐘） | `1766577800` |
| `type` | Token 類型 | `"access"` |

> **安全設計**：`is_admin` 直接從 JWT Token 解析，而非存儲在 localStorage，防止用戶偽造管理員權限。

---

## CSRF (Cross-Site Request Forgery) 防護

### Double Submit Cookie Pattern

當使用 HttpOnly Cookie 認證時，系統自動啟用 CSRF 防護：

**運作流程：**
1. **登入時**
   - 後端生成 CSRF Token (32 bytes 亂數，Base64 URL-safe 編碼後約 43 字元)
   - 設置為非 HttpOnly Cookie (`csrf_token`)
   - 前端可讀取此 Cookie

2. **發送請求時**
   - 前端從 Cookie 讀取 `csrf_token`
   - 將 Token 放入 `X-CSRF-Token` Header
   - 瀏覽器自動附加 `csrf_token` Cookie

3. **後端驗證**
   - 比對 Header 和 Cookie 中的 Token
   - 兩者一致才允許請求

**適用範圍：**
- 以 Cookie 認證的所有請求（含 GET）都必須帶 `X-CSRF-Token`，缺少或不一致回 403
- 使用 Bearer Token 認證時不需要（Token 本身即防護）
- `/api/auth/refresh` 不經 `get_current_user`，不要求 CSRF Header

**實作位置：**
- CSRF 生成: `backend/app/core/cookie_utils.py:generate_csrf_token()`
- CSRF 驗證: `backend/app/core/dependencies.py:_extract_token_from_cookie()`

---

## XSS (Cross-Site Scripting) 保護

### 已實施措施

1. **輸入驗證與清理**
   - Pydantic schemas 驗證所有輸入
   - 內容審核系統過濾惡意內容
   - 文件: `backend/app/services/content_moderation.py`

2. **輸出編碼**
   - FastAPI 自動 JSON 編碼
   - 防止 HTML/JavaScript 注入

3. **HttpOnly Cookie**
   - Token 存儲在 HttpOnly Cookie
   - JavaScript 無法讀取（即使發生 XSS）

4. **Content Security Policy**
   - API 響應採最嚴格策略：`default-src 'none'; img-src 'self'; frame-ancestors 'none'`
   - `/docs`、`/redoc` 豁免（Swagger UI / ReDoc 需載入 CDN 腳本）
   - 同時設置 HSTS、X-Content-Type-Options、X-Frame-Options、Referrer-Policy
   - 文件: `backend/app/middleware/security_headers.py`

---

## SQL 注入防護

### 已實施措施

1. **使用 SQLAlchemy ORM**
   - 自動參數化查詢
   - 防止 SQL 注入

2. **輸入清理**
   - 搜索參數清理: `backend/app/api/admin.py`
   ```python
   # 只允許安全字符：字母、數字、@、.、-、_
   safe_search = re.sub(r'[^\w@.\-]', '', search)
   ```

---

## 敏感資料保護

### 密碼安全

1. **密碼雜湊**
   - 使用 bcrypt 演算法
   - 自動加鹽 (salt)
   - SHA256 預處理避免 bcrypt 72 bytes 限制
   - 密碼最大長度 128 字元（防 DoS）
   - 文件: `backend/app/core/security.py`

2. **密碼強度要求**
   - 最少 8 個字元
   - 必須包含大寫、小寫、數字
   - 拒絕常見弱密碼
   - 文件: `backend/app/schemas/auth.py`

### 個人資訊保護

1. **Email 脫敏**
   - 管理後台顯示時自動脫敏
   - 範例: `user@example.com` → `us***r@example.com`
   - 函數: `backend/app/core/utils.py` (`mask_email`)
   - 使用: `backend/app/api/admin.py`

2. **Email 枚舉防護**
   - 驗證碼錯誤與用戶不存在返回相同錯誤訊息
   - 重新發送驗證碼無論用戶是否存在都返回成功
   - 已驗證的 Email 重新發送也返回成功（不洩露驗證狀態）
   - 防止攻擊者透過錯誤訊息探測有效 Email

3. **撤銷用戶的所有登入狀態**
   - 觸發時機：修改密碼、重置密碼、刪除帳號、管理員封禁（含舉報審核的封禁處分）
   - 使該用戶所有現有 Access / Refresh Token 失效，並以 1008 關閉其所有 WebSocket 連線
   - 使用 Redis 記錄失效時間戳（毫秒；TTL 為 Refresh Token 效期 + 1 天，確保涵蓋所有尚未過期的 Token）
   - 驗證 Access Token 與換發 Token（`/api/auth/refresh`）時比對 Token 的簽發時間（`iat_ms`，毫秒）：
     失效當下或之前簽發的一律拒絕，同一秒內也分得出先後
   - 修改密碼的當前裝置另將手上的 Token 加入黑名單並清除 Cookie，需以新密碼重新登入
   - 文件: `backend/app/services/session.py`、`backend/app/services/token_invalidator.py`

4. **最小權限原則**
   - 普通用戶無法查看其他用戶的完整 email
   - 只有管理員可以查看（且經過脫敏）
   - 密碼重置驗證返回遮罩 email（如 `us***r@example.com`）

### Email 未驗證帳號的限制

- 個人檔案、探索、喜歡、配對、聊天、通知、封鎖／舉報、申訴等功能一律要求 Email 已驗證，
  未驗證時後端回 `403`（`detail.code = "EMAIL_NOT_VERIFIED"`），不只靠前端導頁
- 依資料庫的驗證狀態判斷，不看 Token 裡的舊值：驗證完成後原本的 Token 立即可用
- 未驗證帳號仍可使用認證相關端點：驗證 Email、重寄驗證碼、登出、改密碼、刪除帳號
- 管理員帳號由維運人員直接建立，不受此限制
- 目的：防止用隨便填的 Email 大量建立帳號來洗喜歡、刷信任分或騷擾他人
- 文件: `backend/app/core/dependencies.py`（`get_current_verified_user`）

### 顯示名稱審核

- 顯示名稱與個人簡介一樣要通過敏感詞檢查（建立與修改個人檔案時）；
  它會出現在探索卡片、配對列表與聊天室，比簡介更顯眼

---

## WebSocket 安全

### Token 驗證

1. **連接時驗證**
   - 支援 Cookie 或 Bearer Token
   - 檢查 Token 類型（必須是 access token）
   - 檢查 Token 過期時間
   - 檢查 Token 是否在黑名單中（已登出）
   - 文件: `backend/app/websocket/manager.py`

2. **異常連接清理**
   - 30 秒心跳間隔發送 ping
   - 90 秒無回應超時檢測
   - 自動清理異常斷線
   - 防止資源洩漏
   - 文件: `backend/app/websocket/manager.py`

### 配對授權檢查

1. **聊天訊息（chat_message）**
   - 發送前驗證發送者為配對成員且配對為 ACTIVE（DB 查詢）
   - 非成員無法向配對發送訊息

2. **加入聊天室（join_match）**
   - 加入房間前驗證成員資格（DB 查詢）
   - 防止非成員取得 match_id 後加入房間竊聽訊息

3. **打字指示器（typing）**
   - 發送者必須已在房間內才可廣播（in-memory 檢查）
   - 房間成員資格已由 join_match 的 DB 驗證把關，
     高頻打字事件因此無需逐次查詢 DB
   - 防止非成員對任意配對偽造打字狀態
   - 文件: `backend/app/api/websocket.py`

4. **已讀回條（read_receipt）**
   - 標記前驗證發送者為配對成員，非成員無法把別人的訊息標為已讀

### 圖片訊息內容驗證

- 圖片／GIF 訊息的內容只接受「本站上傳到該配對的檔案路徑」：
  `/uploads/chat/{match_id}/{uuid}.jpg|gif`（及其縮圖），其餘一律拒絕
- 防止把任意外部網址當成圖片送出——對方一打開聊天室就會向該網址發出請求，洩漏 IP 與上線時間
- 前端顯示時再檢查一次，非 `/uploads/` 開頭的圖片網址不會載入
- 文件: `backend/app/api/websocket.py`（`_validate_image_content`）、`frontend/src/components/chat/MessageBubble.vue`

### 多裝置／多分頁連線

- 同一用戶可同時有多條連線（多個分頁或裝置），各自獨立；關掉其中一條不影響其他連線
- 聊天室成員資格以「連線」為單位，離開或斷線只移除該條連線
- 撤銷登入狀態時（改密碼、封禁等）一次關閉該用戶的所有連線
- 文件: `backend/app/websocket/manager.py`

### 圖片上傳驗證

- 上傳的檔案以 Pillow 實際解碼驗證，不信任副檔名與 `Content-Type`；只接受 JPEG / PNG / GIF / WebP
- 像素總數上限 5,000 萬，超過即拒絕（防止小檔案解壓後耗盡記憶體的「解壓縮炸彈」）
- 個人照片與聊天圖片共用同一套檢查
- 文件: `backend/app/services/file_storage.py`（`inspect_image`）

---

## 速率限制（Rate Limiting）

### 已實施措施

0. **全域 IP 速率限制（slowapi + Redis）**
   - 所有 API 端點共用 60 次/分鐘 per IP（application-level 共享計數）
   - 登入/註冊/管理員登入另設 10 次/5 分鐘 per IP（裝飾器獨立計數，與下方 email-based 限制互補）
   - `/health` 健康檢查豁免（供監控輪詢）；`/uploads` 靜態檔案不計入
   - Redis 不可用時自動回退內存計數（單實例部署下行為一致）
   - 429 回應帶 `Retry-After` 與 `X-RateLimit-*` headers（已加入 CORS expose_headers）
   - ⚠️ 反向代理部署時 uvicorn 需以 `--proxy-headers --forwarded-allow-ips='<代理 IP>'` 啟動，才能取得真實用戶 IP
   - 文件: `backend/app/core/rate_limit.py`、測試: `backend/tests/test_rate_limit.py`

1. **登入失敗限制**
   - 使用 Redis 追蹤失敗次數
   - 5 次失敗後鎖定 15 分鐘
   - 文件: `backend/app/services/login_limiter.py`

2. **驗證碼暴力破解防護**
   - 使用 Redis 追蹤驗證失敗次數
   - 5 次失敗後鎖定 15 分鐘
   - 成功驗證後自動清除計數
   - 文件: `backend/app/services/verification_limiter.py`

3. **低信任用戶訊息限制**
   - 見「信任分數系統」章節

4. **每日喜歡次數限制**
   - 使用 Redis 追蹤每日喜歡次數（`like:daily:{user_id}:{date}`，TTL 24h）
   - 免費用戶 50 次/日，超限回傳 429 Too Many Requests
   - Redis 不可用時放行（不阻斷核心功能）
   - 文件: `backend/app/api/discovery.py`

---

## 信任分數系統

### 自動行為監控

MergeMeet 使用信任分數系統自動追蹤用戶行為，維護平台安全。

**安全應用：**

1. **配對排序整合**
   - 高信任用戶優先推薦（5 分權重）
   - 低信任用戶（< 20 分）幾乎不被推薦

2. **自動功能限制**
   - 低信任用戶（< 20 分）每日訊息上限 20 則
   - 使用 Redis 追蹤每日發送次數
   - 防止垃圾訊息和騷擾行為

3. **並發安全**
   - 使用資料庫事務保證分數更新原子性
   - 分數邊界保護（0-100）

**實作位置：**
- 服務層: `backend/app/services/trust_score.py`
- 測試: `backend/tests/test_trust_score.py`
- 文檔: [TRUST_SCORE_SYSTEM.md](./TRUST_SCORE_SYSTEM.md)

---

## 安全配置清單

### ✅ 已實施

- [x] HttpOnly Cookie 認證（防 XSS）
- [x] CSRF Token 防護（Double Submit Cookie）
- [x] SameSite Cookie 屬性
- [x] CORS 配置
- [x] 密碼雜湊 (bcrypt)
- [x] 密碼強度驗證
- [x] SQL 注入防護 (ORM)
- [x] XSS 輸入驗證
- [x] WebSocket token 驗證
- [x] WebSocket 配對授權檢查（chat_message / join_match / typing）
- [x] 異常連接清理
- [x] 資料庫索引優化
- [x] Email 脫敏
- [x] 內容審核系統
- [x] 輸入長度限制
- [x] 登入失敗次數限制（Redis，5 次/15 分鐘）
- [x] 驗證碼暴力破解防護（Redis，5 次/15 分鐘）
- [x] 改密碼／重置密碼／刪除帳號／封禁後撤銷所有登入狀態（Token 全局失效 + 關閉 WebSocket）
- [x] 正式環境強制 Cookie Secure 旗標
- [x] 圖片訊息網址白名單、上傳圖片實際解碼驗證與像素上限
- [x] Email 枚舉防護
- [x] Email 未驗證帳號後端限制功能
- [x] 顯示名稱敏感詞審核
- [x] 信任分防刷（同對象不重複計分、每日上限）
- [x] 驗證碼使用加密安全隨機數生成（secrets.choice）
- [x] 信任分數系統（自動行為監控 + 功能限制）
- [x] Redis 密碼認證（requirepass + 端口僅綁定 127.0.0.1）
- [x] HTTP 安全 Headers（HSTS、CSP、X-Frame-Options、X-Content-Type-Options、Referrer-Policy）
- [x] 照片 EXIF 元資料去除（重新編碼去除 GPS / 設備資訊，並先套用 Orientation 轉正）
- [x] 駁回照片移出公開服務（實體檔案移入 `/uploads` 靜態掛載之外的隔離目錄，僅管理員預覽端點可存取，含認證與路徑穿越防護）
- [x] Docker Compose 密碼可由環境變數覆寫（根目錄 `.env`，見 `.env.example`）
- [x] 全域 IP 速率限制（slowapi + Redis，60 次/分鐘 per IP；認證端點 10 次/5 分鐘）

### ⚠️ 建議改進

詳見 [ROADMAP.md](./ROADMAP.md) Phase 2 安全相關項目。
