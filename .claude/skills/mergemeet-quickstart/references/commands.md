# 指令參考

> 僅列出專案特有指令。通用 Git/Linux 知識請直接詢問 Claude。

---

## Docker

```bash
# 啟動/停止
docker compose up -d
docker compose stop
docker compose down -v          # 完全清理（含資料卷）⚠️

# 狀態與日誌
docker compose ps
docker compose logs -f postgres

# 進入容器
docker exec -it mergemeet_postgres psql -U mergemeet -d mergemeet
docker exec -it mergemeet_redis redis-cli -a mergemeet_redis123
```

### 體驗版（前後端也跑在容器裡）

```bash
# 啟動：migrate → seed → backend → frontend(nginx)，http://localhost:8080
docker compose --profile demo up --build
# 示範帳號 demo@example.com / Demo1234；管理員 admin@example.com / Admin1234（僅供本機）

# 改完程式後重建映像
docker compose --profile demo up --build -d

# 日誌
docker compose --profile demo logs -f backend frontend

# 停止（加 -v 連資料庫與上傳檔一起刪）
docker compose --profile demo down

# 只重跑示範資料（可重複執行）
docker compose --profile demo run --rm seed
```

- 與本機開發共用同一個資料庫 `mergemeet`；上傳檔放在 volume `uploads_data`，**不與本機的 `backend/uploads/` 共用**
  （在另一邊上傳的照片會是破圖，可用 `docker cp backend/uploads/photos/. mergemeet_backend:/data/uploads/photos/` 複製）
- 後端只能跑一個實例（WebSocket 連線表在行程記憶體內），不要用 `--scale`
- 日常開發仍建議前後端跑本機，體驗版用來給別人試用或驗證部署設定

---

## 資料庫

### psql 指令

```bash
docker exec -it mergemeet_postgres psql -U mergemeet -d mergemeet
```

```sql
\dt                    -- 列出資料表
\d+ users              -- 查看表結構
\q                     -- 退出
```

### Alembic 遷移

```bash
cd backend
alembic current                                    # 當前版本
alembic revision --autogenerate -m "描述"          # 生成遷移
alembic upgrade head                               # 執行遷移
alembic downgrade -1                               # 回退一版
```

### 備份

```bash
docker exec mergemeet_postgres pg_dump -U mergemeet mergemeet > backup.sql
docker exec -i mergemeet_postgres psql -U mergemeet -d mergemeet < backup.sql
```

---

## 後端

```bash
cd backend

# 啟動
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload

# 依賴
pip install -r requirements.txt
pip install -r requirements-dev.txt   # 開發工具（Ruff, pre-commit）
pip install -r requirements-test.txt  # 測試相依套件（pytest, httpx, faker）

# 程式碼品質
ruff check app/                       # lint
ruff check app/ --fix                 # lint + 自動修復
ruff format app/                      # 格式化
```

---

## 前端

```bash
cd frontend

# 啟動
npm run dev

# 建置
npm run build
npm run preview

# 依賴
npm install
rm -rf node_modules package-lock.json && npm install  # 清理重裝

# 程式碼品質
npm run lint                          # ESLint 檢查
npm run lint:fix                      # ESLint 自動修復
npm run format                        # Prettier 格式化
npm run format:check                  # Prettier 檢查（不修改）
```

---

## 測試

### 後端 (pytest)

```bash
cd backend
pytest -v                              # 詳細輸出
pytest -v --cov=app                    # 覆蓋率
pytest --cov=app --cov-report=html     # HTML 報告
pytest tests/test_profile.py           # 特定檔案
pytest -x                              # 失敗即停
pytest --lf                            # 重跑失敗
```

### 前端 (vitest)

```bash
cd frontend
npm run test
npm run test:coverage
```

---

## API 測試

```bash
# 健康檢查
curl http://localhost:8000/health

# 登入
curl -X POST http://localhost:8000/api/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"test@example.com","password":"password"}'

# 需認證的端點
curl http://localhost:8000/api/profile \
  -H "Authorization: Bearer $TOKEN"
```
