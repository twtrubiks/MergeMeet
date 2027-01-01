"""管理後台 API"""

import logging
import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import get_current_admin_user
from app.core.utils import mask_email
from app.models.match import BlockedUser, Match, Message
from app.models.report import Report
from app.models.trust_score_log import TrustScoreLog
from app.models.user import User
from app.schemas.admin import (
    BanUserRequest,
    BanUserResponse,
    DashboardStatsResponse,
    ReportDetailResponse,
    ReviewReportRequest,
    ReviewReportResponse,
    TrustScoreLogResponse,
    UnbanUserRequest,
    UnbanUserResponse,
    UserListResponse,
    UserManagementResponse,
)
from app.services.session import revoke_all_sessions
from app.services.trust_score import TrustScoreService

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/stats", response_model=DashboardStatsResponse)
async def get_dashboard_stats(
    current_admin: User = Depends(get_current_admin_user), db: AsyncSession = Depends(get_db)
):
    """
    取得管理後台統計數據

    返回：
    - 用戶統計（總數、活躍、封禁）
    - 配對統計（總數、活躍）
    - 訊息統計
    - 舉報統計（總數、待處理）
    - 封鎖統計
    """
    # 用戶統計（1 次查詢取代 3 次）
    users_result = await db.execute(
        select(
            func.count(User.id).label("total"),
            func.count(User.id).filter(User.is_active.is_(True)).label("active"),
            # 自行刪除帳號（寬限期中）也是 is_active=False，以 ban_reason 區分出真正被停權的
            func.count(User.id)
            .filter(User.is_active.is_(False), User.ban_reason.is_not(None))
            .label("banned"),
        )
    )
    users_row = users_result.one()

    # 配對統計（1 次查詢取代 2 次）
    matches_result = await db.execute(
        select(
            func.count(Match.id).label("total"),
            func.count(Match.id).filter(Match.status == "ACTIVE").label("active"),
        )
    )
    matches_row = matches_result.one()

    # 訊息統計
    total_messages_result = await db.execute(select(func.count(Message.id)))
    total_messages = total_messages_result.scalar()

    # 舉報統計（1 次查詢取代 2 次）
    reports_result = await db.execute(
        select(
            func.count(Report.id).label("total"),
            func.count(Report.id).filter(Report.status == "PENDING").label("pending"),
        )
    )
    reports_row = reports_result.one()

    # 封鎖統計
    total_blocked_result = await db.execute(select(func.count(BlockedUser.id)))
    total_blocked_users = total_blocked_result.scalar()

    return DashboardStatsResponse(
        total_users=users_row.total,
        active_users=users_row.active,
        banned_users=users_row.banned,
        total_matches=matches_row.total,
        active_matches=matches_row.active,
        total_messages=total_messages,
        total_reports=reports_row.total,
        pending_reports=reports_row.pending,
        total_blocked_users=total_blocked_users,
    )


@router.get("/reports", response_model=list[ReportDetailResponse])
async def get_all_reports(
    status_filter: str = Query(None, description="篩選狀態: PENDING, APPROVED, REJECTED"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    取得所有舉報記錄

    支援：
    - 狀態篩選
    - 分頁
    """
    query = select(Report)

    # 狀態篩選
    if status_filter:
        query = query.where(Report.status == status_filter)

    # 排序（最新的在前）
    query = query.order_by(Report.created_at.desc())

    # 分頁
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    result = await db.execute(query)
    reports = result.scalars().all()

    if not reports:
        return []

    # 批次載入：收集所有相關用戶 ID（修復：避免 N+1 查詢）
    user_ids = set()
    for report in reports:
        user_ids.add(report.reporter_id)
        user_ids.add(report.reported_user_id)

    # 批次查詢所有用戶（1 次查詢取代 2N 次）
    users_result = await db.execute(select(User).where(User.id.in_(user_ids)))
    users_by_id = {u.id: u for u in users_result.scalars().all()}

    # 組裝響應
    response = []
    for report in reports:
        reporter = users_by_id.get(report.reporter_id)
        reported_user = users_by_id.get(report.reported_user_id)

        if reporter and reported_user:
            response.append(
                ReportDetailResponse(
                    id=str(report.id),
                    reporter_id=str(report.reporter_id),
                    reporter_email=mask_email(reporter.email),  # 脫敏處理保護隱私
                    reported_user_id=str(report.reported_user_id),
                    reported_user_email=mask_email(reported_user.email),  # 脫敏處理保護隱私
                    report_type=report.report_type,
                    reason=report.reason,
                    evidence=report.evidence,
                    status=report.status,
                    admin_notes=report.admin_notes,
                    created_at=report.created_at,
                    reviewed_at=report.reviewed_at,
                    reviewed_by=str(report.reviewed_by) if report.reviewed_by else None,
                )
            )

    return response


@router.post("/reports/{report_id}/review", response_model=ReviewReportResponse)
async def review_report(
    report_id: uuid.UUID,
    request: ReviewReportRequest,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    處理舉報

    管理員可以：
    - 批准舉報 (APPROVED)
    - 拒絕舉報 (REJECTED)
    - 標記為審查中 (UNDER_REVIEW)
    - 對被舉報用戶採取行動（警告、封禁）
    """
    # 取得舉報
    result = await db.execute(select(Report).where(Report.id == report_id))
    report = result.scalar_one_or_none()

    if not report:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="舉報不存在")

    # 已結案（成立／駁回）的舉報不可再改判：扣分、補償、警告次數都已生效，
    # 來回切換會對同一用戶重複加扣分
    previous_status = report.status
    if previous_status in ("APPROVED", "REJECTED") and request.status != previous_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="此舉報已結案，無法變更審核結果"
        )
    newly_approved = request.status == "APPROVED" and previous_status != "APPROVED"
    newly_rejected = request.status == "REJECTED" and previous_status != "REJECTED"

    # 更新舉報狀態
    report.status = request.status
    report.admin_notes = request.admin_notes
    report.reviewed_at = func.now()
    report.reviewed_by = current_admin.id

    # 取得被舉報用戶（action 或 APPROVED 都需要）
    reported_user = None
    if request.action or request.status == "APPROVED":
        user_result = await db.execute(select(User).where(User.id == report.reported_user_id))
        reported_user = user_result.scalar_one_or_none()

    # 根據處理結果採取行動
    user_banned = False
    if request.action and reported_user:
        if request.action == "BAN_USER":
            if reported_user.is_admin:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, detail="不能封禁管理員"
                )
            reported_user.is_active = False
            reported_user.ban_reason = f"舉報: {report.reason}"
            reported_user.banned_until = None  # 永久封禁
            user_banned = True
        elif request.action == "WARNING":
            reported_user.warning_count += 1

    # 舉報被確認時（首次 APPROVED），扣分 -10 並增加警告次數（避免與 action=WARNING 重複累加）
    if newly_approved and reported_user and request.action != "WARNING":
        reported_user.warning_count += 1

    await db.commit()

    # 停權立即生效：既有 Token 與 WebSocket 連接一併失效
    if user_banned:
        await revoke_all_sessions(str(reported_user.id))

    if newly_approved:
        await TrustScoreService.adjust_score(
            db, report.reported_user_id, "report_confirmed", reason=f"舉報 {report.id} 成立"
        )
        logger.info("Trust score -10 for user %s (report_confirmed)", report.reported_user_id)

    # 舉報駁回：補償被誤報用戶（上限為預設分 50，由 RECOVERY_ACTIONS 規則控制）
    if newly_rejected:
        await TrustScoreService.adjust_score(
            db, report.reported_user_id, "report_rejected", reason=f"舉報 {report.id} 駁回補償"
        )
        logger.info("Trust score +5 for user %s (report_rejected)", report.reported_user_id)

    return {
        "success": True,
        "message": "舉報已處理",
        "report_id": str(report.id),
        "status": report.status,
    }


def escape_like_pattern(pattern: str) -> str:
    """
    轉義 SQL LIKE 模式中的特殊字符

    LIKE 特殊字符：
    - % : 匹配任意數量字符
    - _ : 匹配單個字符
    - \\ : 轉義字符本身

    Args:
        pattern: 原始搜尋字串

    Returns:
        轉義後的安全字串
    """
    # 先轉義反斜線，再轉義 % 和 _
    pattern = pattern.replace("\\", "\\\\")
    pattern = pattern.replace("%", "\\%")
    pattern = pattern.replace("_", "\\_")
    return pattern


@router.get("/users", response_model=UserListResponse)
async def get_all_users(
    search: str = Query(None, description="搜尋 email", max_length=100),
    is_active: bool = Query(None, description="篩選啟用狀態"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    取得所有用戶列表

    支援：
    - Email 搜尋（安全過濾）
    - 狀態篩選
    - 分頁（total 為符合條件的總筆數）
    """
    query = select(User)

    # 搜尋（修復：多層安全防護）
    if search:
        # 1. 只允許安全字符：字母、數字、@、.、-（移除 _ 因為它是 LIKE 特殊字符）
        safe_search = re.sub(r"[^\w@.\-]", "", search)
        if safe_search:
            # 2. 轉義 LIKE 特殊字符（防止 LIKE 注入）
            escaped_search = escape_like_pattern(safe_search)
            # 3. 使用參數化查詢（SQLAlchemy ORM 自動處理）
            query = query.where(User.email.ilike(f"%{escaped_search}%"))

    # 狀態篩選
    if is_active is not None:
        query = query.where(User.is_active == is_active)

    # 計算總數
    total_result = await db.execute(select(func.count()).select_from(query.subquery()))
    total = total_result.scalar()

    # 排序（同一批建立的用戶 created_at 相同，加上 id 才不會在換頁時重複或漏掉）
    query = query.order_by(User.created_at.desc(), User.id)

    # 分頁
    offset = (page - 1) * page_size
    query = query.offset(offset).limit(page_size)

    result = await db.execute(query)
    users = result.scalars().all()

    return UserListResponse(
        users=[
            UserManagementResponse(
                id=str(user.id),
                email=user.email,
                is_active=user.is_active,
                is_admin=user.is_admin,
                trust_score=user.trust_score,  # Pydantic validator 處理 NULL
                warning_count=user.warning_count,  # Pydantic validator 處理 NULL
                ban_reason=user.ban_reason,
                banned_until=user.banned_until,
                created_at=user.created_at,
                email_verified=user.email_verified,
            )
            for user in users
        ],
        total=total,
    )


# 信任分日誌中指向另一位用戶的原因格式（見 TrustScoreService.award_from_peer、safety.block_user）
_PEER_REASON_PREFIXES = ("received_like:", "match_created:", "blocked_by:")


def _peer_id_from_reason(reason: str | None) -> uuid.UUID | None:
    """從信任分日誌的原因取出對方用戶 ID；不是這類原因則回傳 None"""
    if not reason or not reason.startswith(_PEER_REASON_PREFIXES):
        return None
    try:
        return uuid.UUID(reason.split(":", 1)[1])
    except ValueError:
        return None


@router.get("/users/{user_id}/trust-logs", response_model=list[TrustScoreLogResponse])
async def get_user_trust_logs(
    user_id: uuid.UUID,
    limit: int = Query(50, ge=1, le=200, description="回傳筆數上限"),
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    查詢用戶信任分數變更歷史（最新在前）

    供用戶對扣分提出爭議時追溯原因與時間點
    """
    # 確認用戶存在
    result = await db.execute(select(User.id).where(User.id == user_id))
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用戶不存在")

    result = await db.execute(
        select(TrustScoreLog)
        .where(TrustScoreLog.user_id == user_id)
        .order_by(TrustScoreLog.created_at.desc())
        .limit(limit)
    )
    logs = result.scalars().all()

    # 喜歡、配對、封鎖的原因以「動作:對方用戶 ID」記錄（用來防止重複加扣分）。
    # 管理員看 ID 無從判斷是誰，一併查出對方的 Email
    peer_ids = {log.id: _peer_id_from_reason(log.reason) for log in logs}
    peer_emails: dict[uuid.UUID, str] = {}
    wanted = {peer_id for peer_id in peer_ids.values() if peer_id}
    if wanted:
        rows = await db.execute(select(User.id, User.email).where(User.id.in_(wanted)))
        peer_emails = dict(rows.all())

    return [
        TrustScoreLogResponse(
            id=str(log.id),
            action=log.action,
            adjustment=log.adjustment,
            new_score=log.new_score,
            reason=log.reason,
            related_user_email=peer_emails.get(peer_ids[log.id]),
            created_at=log.created_at,
        )
        for log in logs
    ]


@router.post("/users/ban", response_model=BanUserResponse)
async def ban_user(
    request: BanUserRequest,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    封禁用戶

    可設定封禁期限，或永久封禁
    """
    # 取得用戶
    result = await db.execute(select(User).where(User.id == request.user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用戶不存在")

    # 不能封禁管理員
    if user.is_admin:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能封禁管理員")

    # 設定封禁
    user.is_active = False
    user.ban_reason = request.reason

    if request.duration_days:
        user.banned_until = datetime.now(UTC) + timedelta(days=request.duration_days)
    else:
        user.banned_until = None  # 永久封禁

    await db.commit()

    # 停權立即生效：既有 Token 與 WebSocket 連接一併失效
    await revoke_all_sessions(str(user.id))

    return {
        "success": True,
        "message": "用戶已被封禁",
        "user_id": str(user.id),
        "banned_until": user.banned_until.isoformat() if user.banned_until else "永久",
    }


@router.post("/users/unban", response_model=UnbanUserResponse)
async def unban_user(
    request: UnbanUserRequest,
    current_admin: User = Depends(get_current_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """
    解封用戶
    """
    # 取得用戶
    result = await db.execute(select(User).where(User.id == request.user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用戶不存在")

    # 解封（自行刪除帳號的寬限期中則維持停用，由用戶重新登入復原，
    # 否則清理任務到期時會刪掉一個啟用中的帳號）
    user.is_active = user.deleted_at is None
    user.ban_reason = None
    user.banned_until = None

    await db.commit()

    return {"success": True, "message": "用戶已解封", "user_id": str(user.id)}
