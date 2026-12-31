"""探索與配對 API

TODO [Redis 擴展] 效能優化時可加入 Redis 快取

目前每次請求都直接查詢資料庫。當用戶量增加、查詢效能成為瓶頸時，
可以考慮使用 Redis 快取以下資料：

1. 推薦用戶快取（browse_users）：
   Redis Key 設計：
   - discovery:browse:{user_id}:{hash(偏好設定)} - 推薦用戶 ID 列表 (List, TTL: 5-10 分鐘)
   - 當用戶更新偏好設定時，清除該用戶的快取

2. 配對列表快取（get_matches）：
   Redis Key 設計：
   - discovery:matches:{user_id} - 配對摘要 JSON (String, TTL: 1-2 分鐘)
   - 當有新配對、配對狀態變更、新訊息時，清除相關用戶的快取

3. 熱門用戶快取：
   Redis Key 設計：
   - discovery:popular - 熱門用戶 ID 列表 (Sorted Set by 活躍度分數)
   - 定期更新（每小時）

快取失效策略：
- 用戶互動（like/pass/unmatch）時主動清除相關快取
- 使用較短的 TTL 確保資料新鮮度
- 可考慮使用 Redis 的 pub/sub 做跨實例快取失效通知
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta

import redis.asyncio as redis
from dateutil.relativedelta import relativedelta
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, case, delete, func, null, or_, select, union_all
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.dependencies import get_current_verified_user
from app.models.match import BlockedUser, Like, Match, Message, Pass
from app.models.notification import Notification
from app.models.profile import Profile
from app.models.user import User
from app.schemas.discovery import (
    ExpandSuggestionsResponse,
    LikeResponse,
    MatchSummary,
    PassResponse,
    ProfileCard,
    RewindResponse,
    UnmatchResponse,
)
from app.services.matching_service import compute_common_interests, matching_service
from app.services.redis_client import redis_client
from app.services.trust_score import TrustScoreService

logger = logging.getLogger(__name__)

# 每日喜歡次數限制
FREE_DAILY_LIKE_LIMIT = 50

router = APIRouter()


async def _get_browse_profile(db: AsyncSession, user_id: uuid.UUID) -> Profile:
    """取得瀏覽者 profile（預先加載 interests），未建檔或未設位置則 400"""
    result = await db.execute(
        select(Profile).options(selectinload(Profile.interests)).where(Profile.user_id == user_id)
    )
    my_profile = result.scalar_one_or_none()

    if not my_profile:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="請先完成個人檔案設定")

    if not my_profile.location:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="請先設定您的位置")

    return my_profile


@router.get("/browse", response_model=list[ProfileCard])
async def browse_users(
    limit: int = Query(20, ge=1, le=50, description="返回數量"),
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """
    瀏覽可配對用戶

    篩選條件:
    - 根據用戶的偏好設定（年齡、距離、性別）
    - 排除已喜歡、已配對、已封鎖的用戶
    - 按配對分數排序
    """
    my_profile = await _get_browse_profile(db, current_user.id)
    return await matching_service.browse_candidates(db, current_user.id, my_profile, limit)


@router.get(
    "/expand-suggestions",
    response_model=ExpandSuggestionsResponse,
    response_model_exclude_none=True,
)
async def get_expand_suggestions(
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """
    空池時的偏好放寬建議

    試算放寬距離（×2）或年齡（±5）後能多看到幾位候選人，只回傳有幫助的建議。
    不會自動修改偏好，由前端讓用戶一鍵套用（PATCH /api/profile）。
    """
    my_profile = await _get_browse_profile(db, current_user.id)
    suggestions = await matching_service.expand_suggestions(db, current_user.id, my_profile)
    return ExpandSuggestionsResponse(suggestions=suggestions)


@router.get("/likes-you", response_model=list[ProfileCard])
async def get_likes_you(
    limit: int = Query(50, ge=1, le=100, description="返回數量"),
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """誰喜歡我 - 喜歡我但我尚未回應的用戶列表

    從這裡按喜歡必定觸發配對（對方已喜歡我）。

    排除:
    - 我已喜歡的用戶（互相喜歡時配對必已成立，涵蓋已配對與曾配對）
    - 已封鎖（雙向）的用戶
    - 24 小時內我跳過的用戶（與探索列表的排除規則一致）

    不需完成個人檔案即可查看；瀏覽者未設定位置時距離為 None。
    依對方喜歡我的時間排序（新到舊）。
    """
    # 瀏覽者自己的 profile（用於算共同興趣與距離）；未建檔不阻擋查看
    viewer_result = await db.execute(
        select(Profile)
        .options(selectinload(Profile.interests))
        .where(Profile.user_id == current_user.id)
    )
    viewer_profile = viewer_result.scalar_one_or_none()
    viewer_interests = [i.name for i in viewer_profile.interests] if viewer_profile else []

    if viewer_profile is not None and viewer_profile.location is not None:
        distance_col = (
            func.ST_Distance(Profile.location, viewer_profile.location, True) / 1000
        ).label("distance_km")
    else:
        distance_col = null().label("distance_km")

    # 排除清單（與 matching_service._candidate_query 的排除語意一致）
    pass_cutoff = datetime.now(UTC) - timedelta(hours=24)
    excluded_users = union_all(
        # 我已喜歡的用戶（互相喜歡必成配對，故也涵蓋配對狀態）
        select(Like.to_user_id.label("user_id")).where(Like.from_user_id == current_user.id),
        # 已配對的用戶（防禦性排除：即使 like 記錄異常遺失也不洩漏）
        select(
            case((Match.user1_id == current_user.id, Match.user2_id), else_=Match.user1_id).label(
                "user_id"
            )
        ).where(
            or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id),
            Match.status == "ACTIVE",
        ),
        # 我封鎖的用戶
        select(BlockedUser.blocked_id.label("user_id")).where(
            BlockedUser.blocker_id == current_user.id
        ),
        # 封鎖我的用戶
        select(BlockedUser.blocker_id.label("user_id")).where(
            BlockedUser.blocked_id == current_user.id
        ),
        # 24h 內我跳過的用戶
        select(Pass.to_user_id.label("user_id")).where(
            Pass.from_user_id == current_user.id,
            Pass.passed_at > pass_cutoff,
        ),
    ).subquery("excluded")

    result = await db.execute(
        select(Profile, distance_col)
        .join(Like, Like.from_user_id == Profile.user_id)
        .join(User, Profile.user_id == User.id)
        .options(
            selectinload(Profile.user),
            selectinload(Profile.photos),
            selectinload(Profile.interests),
        )
        .where(
            and_(
                Like.to_user_id == current_user.id,
                Profile.is_visible.is_(True),
                Profile.is_complete.is_(True),
                User.is_active.is_(True),
                Profile.user_id.notin_(select(excluded_users.c.user_id)),
            )
        )
        .order_by(Like.created_at.desc())
        .limit(limit)
    )

    today = datetime.today().date()
    cards = []
    for profile, distance_km in result.all():
        age = relativedelta(today, profile.user.date_of_birth).years
        interests = [interest.name for interest in profile.interests]
        cards.append(
            ProfileCard(
                user_id=profile.user_id,
                display_name=profile.display_name,
                age=age,
                gender=profile.gender,
                bio=profile.bio,
                location_name=profile.location_name,
                distance_km=round(distance_km, 1) if distance_km is not None else None,
                interests=interests,
                common_interests=compute_common_interests(viewer_interests, interests),
                photos=[photo.url for photo in profile.public_photos],
                last_active=profile.last_active,
            )
        )

    return cards


# ========== like_user 輔助函數 ==========


def _get_user_avatar(profile: Profile | None) -> str | None:
    """取得用戶頭像 URL（僅公開可見照片，排除審核駁回）

    Args:
        profile: 用戶的 Profile 對象

    Returns:
        頭像 URL，如果沒有則返回 None
    """
    if not profile:
        return None
    public_photos = profile.public_photos
    if not public_photos:
        return None
    # 優先取 is_profile_picture 的照片，否則取第一張
    profile_photo = next((p for p in public_photos if p.is_profile_picture), None)
    return profile_photo.url if profile_photo else public_photos[0].url


async def _validate_like_request(
    user_id: uuid.UUID, current_user: User, db: AsyncSession
) -> tuple[bool, int, str, Profile | None]:
    """驗證喜歡請求

    驗證:
    - 不能喜歡自己
    - 是否已經喜歡過
    - 對方用戶是否存在且可見

    Args:
        user_id: 目標用戶 ID
        current_user: 當前用戶
        db: 資料庫 session

    Returns:
        (is_valid, status_code, error_detail, target_profile)
    """
    # 不能喜歡自己
    if user_id == current_user.id:
        return False, status.HTTP_400_BAD_REQUEST, "不能喜歡自己", None

    # 檢查是否已經喜歡
    result = await db.execute(
        select(Like).where(and_(Like.from_user_id == current_user.id, Like.to_user_id == user_id))
    )
    if result.scalar_one_or_none():
        return False, status.HTTP_400_BAD_REQUEST, "已經喜歡過此用戶", None

    # 任一方封鎖了對方就不能喜歡（否則被封鎖者仍能送出喜歡、甚至促成配對後傳訊息）
    # 回應與「不存在」相同，不透露封鎖狀態
    result = await db.execute(
        select(BlockedUser.id).where(
            or_(
                and_(BlockedUser.blocker_id == current_user.id, BlockedUser.blocked_id == user_id),
                and_(BlockedUser.blocker_id == user_id, BlockedUser.blocked_id == current_user.id),
            )
        )
    )
    if result.first():
        return False, status.HTTP_404_NOT_FOUND, "用戶不存在或不可見", None

    # 檢查對方用戶是否存在且可見（排除已停用/已刪除帳號）
    result = await db.execute(
        select(Profile)
        .join(User, Profile.user_id == User.id)
        .where(
            and_(
                Profile.user_id == user_id,
                Profile.is_visible.is_(True),
                Profile.is_complete.is_(True),
                User.is_active.is_(True),
            )
        )
    )
    target_profile = result.scalar_one_or_none()
    if not target_profile:
        return False, status.HTTP_404_NOT_FOUND, "用戶不存在或不可見", None

    return True, 0, "", target_profile


async def _create_like_record(
    from_user_id: uuid.UUID, to_user_id: uuid.UUID, db: AsyncSession
) -> tuple[bool, int, str, Like | None]:
    """創建 Like 記錄（含並發處理）

    Args:
        from_user_id: 發起者 ID
        to_user_id: 目標用戶 ID
        db: 資料庫 session

    Returns:
        (success, status_code, error_detail, like_record)
    """
    # 同一對用戶的喜歡必須依序處理：兩人同時互相喜歡時，雙方交易都看不到對方
    # 尚未提交的 Like，結果兩筆 Like 都寫入卻沒有配對，之後也無法補救。
    # 以排序後的用戶對取交易級 advisory lock，後到者等前者提交後才繼續。
    first_id, second_id = sorted((str(from_user_id), str(to_user_id)))
    await db.execute(
        select(func.pg_advisory_xact_lock(func.hashtextextended(f"like:{first_id}:{second_id}", 0)))
    )

    like = Like(from_user_id=from_user_id, to_user_id=to_user_id)
    db.add(like)

    try:
        await db.flush()  # 先刷新以檢測唯一約束
        return True, 0, "", like
    except IntegrityError:
        # 並發情況下，另一個請求已創建了同樣的喜歡記錄
        await db.rollback()
        return False, status.HTTP_400_BAD_REQUEST, "已經喜歡過此用戶", None


async def _check_mutual_like_and_create_match(
    current_user_id: uuid.UUID, target_user_id: uuid.UUID, db: AsyncSession
) -> tuple[bool, uuid.UUID | None, str | None]:
    """檢查是否互相喜歡並創建配對

    Args:
        current_user_id: 當前用戶 ID
        target_user_id: 目標用戶 ID
        db: 資料庫 session

    Returns:
        (is_match, match_id, error_detail)
    """
    # 檢查對方是否也喜歡我（使用 SELECT FOR UPDATE 鎖定，避免競態條件）
    result = await db.execute(
        select(Like)
        .where(and_(Like.from_user_id == target_user_id, Like.to_user_id == current_user_id))
        .with_for_update()
    )
    mutual_like = result.scalar_one_or_none()

    if not mutual_like:
        return False, None, None

    # 有互相喜歡，建立配對
    # 保證 user1_id < user2_id
    user1_id = min(current_user_id, target_user_id, key=lambda x: str(x))
    user2_id = max(current_user_id, target_user_id, key=lambda x: str(x))

    # 檢查是否已存在配對
    result = await db.execute(
        select(Match).where(and_(Match.user1_id == user1_id, Match.user2_id == user2_id))
    )
    existing_match = result.scalar_one_or_none()

    if existing_match:
        # 如果配對曾經取消，重新啟用
        if existing_match.status == "UNMATCHED":
            existing_match.status = "ACTIVE"
            existing_match.matched_at = func.now()
            existing_match.unmatched_at = None
            existing_match.unmatched_by = None
        return True, existing_match.id, None

    # 建立新配對
    match = Match(user1_id=user1_id, user2_id=user2_id, status="ACTIVE")
    db.add(match)

    try:
        await db.flush()
        return True, match.id, None
    except IntegrityError:
        # 並發情況下，另一個請求已創建了配對
        db.expunge(match)  # 從 session 移除失敗的 match 對象
        result = await db.execute(
            select(Match).where(and_(Match.user1_id == user1_id, Match.user2_id == user2_id))
        )
        existing_match = result.scalar_one_or_none()
        if existing_match:
            return True, existing_match.id, None
        # 如果還是查不到，說明有其他問題
        await db.rollback()
        return False, None, "配對創建失敗"


async def _send_like_notifications(
    is_match: bool,
    match_id: uuid.UUID | None,
    current_user_id: uuid.UUID,
    target_user_id: uuid.UUID,
    db: AsyncSession,
) -> None:
    """發送喜歡/配對通知（含持久化）

    Args:
        is_match: 是否為配對
        match_id: 配對 ID（如果是配對）
        current_user_id: 當前用戶 ID
        target_user_id: 目標用戶 ID
        db: 資料庫 session
    """
    # 在函數內部 import 避免循環依賴
    from app.websocket.manager import manager

    if is_match and match_id:
        # 【通知類型 1】新配對通知 (notification_match)
        # 查詢當前用戶的 Profile 資訊（用於通知內容）
        current_profile_result = await db.execute(
            select(Profile)
            .options(selectinload(Profile.photos))
            .where(Profile.user_id == current_user_id)
        )
        current_profile = current_profile_result.scalar_one_or_none()

        # 查詢對方的 Profile 資訊（用 selectinload 載入 photos）
        target_profile_result = await db.execute(
            select(Profile)
            .options(selectinload(Profile.photos))
            .where(Profile.user_id == target_user_id)
        )
        target_profile = target_profile_result.scalar_one_or_none()

        current_name = current_profile.display_name if current_profile else "用戶"
        target_name = target_profile.display_name if target_profile else "用戶"
        current_avatar = _get_user_avatar(current_profile)
        target_avatar = _get_user_avatar(target_profile)

        # 持久化通知到資料庫（給對方）
        notification_for_target = Notification(
            user_id=target_user_id,
            type="notification_match",
            title="新配對成功！",
            content=f"你和 {current_name} 配對成功了！",
            data={
                "match_id": str(match_id),
                "matched_user_id": str(current_user_id),
                "matched_user_name": current_name,
                "matched_user_avatar": current_avatar,
            },
        )
        db.add(notification_for_target)

        # 持久化通知到資料庫（給當前用戶）
        notification_for_current = Notification(
            user_id=current_user_id,
            type="notification_match",
            title="新配對成功！",
            content=f"你和 {target_name} 配對成功了！",
            data={
                "match_id": str(match_id),
                "matched_user_id": str(target_user_id),
                "matched_user_name": target_name,
                "matched_user_avatar": target_avatar,
            },
        )
        db.add(notification_for_current)
        await db.commit()
        logger.info(
            f"Persisted notification_match for users {target_user_id} and {current_user_id}"
        )

        # 發送 WebSocket 通知給對方（配對成功，包含 notification_id 讓前端可以標記已讀）
        await manager.send_personal_message(
            str(target_user_id),
            {
                "type": "notification_match",
                "notification_id": str(notification_for_target.id),
                "match_id": str(match_id),
                "matched_user_id": str(current_user_id),
                "matched_user_name": current_name,
                "matched_user_avatar": current_avatar,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
        logger.info(f"Sent notification_match to user {target_user_id} for match {match_id}")

        # 發送 WebSocket 通知給當前用戶（配對成功，包含 notification_id 讓前端可以標記已讀）
        await manager.send_personal_message(
            str(current_user_id),
            {
                "type": "notification_match",
                "notification_id": str(notification_for_current.id),
                "match_id": str(match_id),
                "matched_user_id": str(target_user_id),
                "matched_user_name": target_name,
                "matched_user_avatar": target_avatar,
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
        logger.info(f"Sent notification_match to user {current_user_id} for match {match_id}")
    else:
        # 【通知類型 2】有人喜歡你通知 (notification_liked)
        # 對方還沒喜歡我，發送「有人喜歡你」通知給對方
        # 注意：通知本身不透露是誰喜歡，由「誰喜歡我」頁揭曉

        # 持久化通知到資料庫
        notification_liked = Notification(
            user_id=target_user_id,
            type="notification_liked",
            title="有人喜歡你！",
            content="有人對你心動了，快去看看是誰吧！",
            data={},
        )
        db.add(notification_liked)
        await db.commit()
        logger.info(f"Persisted notification_liked for user {target_user_id}")

        # 發送 WebSocket 通知（包含 notification_id 讓前端可以標記已讀）
        await manager.send_personal_message(
            str(target_user_id),
            {
                "type": "notification_liked",
                "notification_id": str(notification_liked.id),
                "timestamp": datetime.now(UTC).isoformat(),
            },
        )
        logger.info(f"Sent notification_liked to user {target_user_id}")


async def _check_and_increment_daily_like(user_id: uuid.UUID) -> tuple[bool, int]:
    """原子性檢查並增加每日喜歡計數

    使用 INCR-then-check 避免 GET+INCR 的 TOCTOU 競態條件。

    Returns:
        (allowed, count): 是否允許喜歡，以及當前計數。
        Redis 不可用時回傳 (True, -1) 放行。
    """
    try:
        conn = await redis_client.get_connection()
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        key = f"like:daily:{user_id}:{today}"
        new_count = await conn.incr(key)
        if new_count == 1:
            await conn.expire(key, 86400)
        if new_count > FREE_DAILY_LIKE_LIMIT:
            await conn.decr(key)
            return False, new_count - 1

        return True, new_count
    except (ConnectionError, redis.RedisError):
        logger.warning(f"Redis unavailable, skipping daily like limit for user {user_id}")
        return True, -1


async def _refund_daily_like(user_id: uuid.UUID) -> None:
    """退還一次每日喜歡額度（喜歡沒有成立時呼叫）"""
    try:
        conn = await redis_client.get_connection()
        today = datetime.now(UTC).strftime("%Y-%m-%d")
        await conn.decr(f"like:daily:{user_id}:{today}")
    except (ConnectionError, redis.RedisError):
        logger.warning(f"Redis unavailable, daily like not refunded for user {user_id}")


@router.post("/like/{user_id}", response_model=LikeResponse)
async def like_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """喜歡用戶 - 協調器

    流程：
    0. 檢查每日喜歡次數限制
    1. 驗證請求（不能喜歡自己、已喜歡、對方存在）
    2. 創建 Like 記錄
    3. 檢查互相喜歡並創建配對
    4. 提交事務
    5. 發送通知
    """
    # rollback 會讓 current_user 的屬性過期，之後還要用到的 id 先取出
    liker_id = current_user.id

    # 0. 檢查每日喜歡次數限制（原子性 INCR-then-check）
    allowed, _count = await _check_and_increment_daily_like(liker_id)
    if not allowed:
        tomorrow = (datetime.now(UTC) + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0, tzinfo=UTC
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "message": "今日喜歡次數已達上限",
                "daily_limit": FREE_DAILY_LIKE_LIMIT,
                "remaining": 0,
                "reset_at": tomorrow.isoformat(),
            },
        )

    # 額度已先扣（原子性檢查需要），喜歡沒有成立就退還：
    # 重複點擊、對方已不可見等失敗不該消耗每日次數
    try:
        # 1. 驗證請求
        is_valid, status_code, error, _ = await _validate_like_request(user_id, current_user, db)
        if not is_valid:
            raise HTTPException(status_code=status_code, detail=error)

        # 2. 創建 Like 記錄
        success, status_code, error, _ = await _create_like_record(liker_id, user_id, db)
        if not success:
            raise HTTPException(status_code=status_code, detail=error)

        # 3. 檢查互相喜歡並創建配對
        is_match, match_id, error = await _check_mutual_like_and_create_match(liker_id, user_id, db)
        if error:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=error)

        # 4. 提交事務
        await db.commit()
    except Exception:
        await db.rollback()
        await _refund_daily_like(liker_id)
        raise

    # 5. 信任分數調整（同一對象只算一次、每日有上限，見 TrustScoreService.award_from_peer）
    # 被喜歡者 +1 分
    await TrustScoreService.award_from_peer(db, user_id, "received_like", liker_id)

    # 配對成功時：雙方各 +2 分
    if is_match:
        await TrustScoreService.award_from_peer(db, liker_id, "match_created", user_id)
        await TrustScoreService.award_from_peer(db, user_id, "match_created", liker_id)

    # 6. 發送通知
    await _send_like_notifications(is_match, match_id, liker_id, user_id, db)

    return LikeResponse(liked=True, is_match=is_match, match_id=match_id)


@router.post("/pass/{user_id}", response_model=PassResponse)
async def pass_user(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """
    跳過用戶

    記錄跳過操作，24 小時內跳過的用戶不會再次出現。
    24 小時後可重新配對（類似 Tinder），給用戶第二次機會。
    """
    # 不能跳過自己
    if user_id == current_user.id:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="不能跳過自己")

    # 原子 upsert：已跳過則更新時間，避免「先查再刪再插」在併發雙擊時撞唯一約束回 500
    stmt = (
        pg_insert(Pass)
        .values(from_user_id=current_user.id, to_user_id=user_id)
        .on_conflict_do_update(constraint="unique_pass", set_={"passed_at": func.now()})
    )
    try:
        await db.execute(stmt)
        await db.commit()
    except IntegrityError:
        # 目標用戶不存在（外鍵違反）
        await db.rollback()
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="用戶不存在") from None

    return {"passed": True, "message": "已跳過此用戶"}


@router.delete("/pass/{user_id}", response_model=RewindResponse)
async def rewind_pass(
    user_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """撤銷跳過（Rewind）

    刪除我對該用戶的跳過記錄，讓對方立即重新出現在探索列表。
    只支援撤銷 Pass：Like 可能已觸發配對與通知（對方甚至已發訊息），
    撤銷會傷及對方體驗，故不提供。
    """
    result = await db.execute(
        delete(Pass).where(and_(Pass.from_user_id == current_user.id, Pass.to_user_id == user_id))
    )
    await db.commit()

    if result.rowcount == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="沒有可撤銷的跳過記錄")

    return {"rewound": True, "message": "已撤銷跳過"}


@router.get("/matches", response_model=list[MatchSummary])
async def get_matches(
    current_user: User = Depends(get_current_verified_user), db: AsyncSession = Depends(get_db)
):
    """
    取得我的所有配對

    返回配對列表，包含對方的基本資訊

    優化：批次載入資料，避免 N+1 查詢問題
    """
    # 查詢所有活躍的配對
    result = await db.execute(
        select(Match)
        .where(
            and_(
                or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id),
                Match.status == "ACTIVE",
            )
        )
        .order_by(Match.matched_at.desc())
    )
    matches = result.scalars().all()

    if not matches:
        return []

    # 瀏覽者自己的興趣（用於算共同興趣）；未建檔視為無興趣，不阻擋配對列表
    viewer_result = await db.execute(
        select(Profile)
        .options(selectinload(Profile.interests))
        .where(Profile.user_id == current_user.id)
    )
    viewer_profile = viewer_result.scalar_one_or_none()
    viewer_interests = [i.name for i in viewer_profile.interests] if viewer_profile else []

    # 批次載入：收集所有需要的 ID
    match_ids = [match.id for match in matches]
    matched_user_ids = [
        match.user2_id if match.user1_id == current_user.id else match.user1_id for match in matches
    ]

    # 批次查詢 1：所有配對用戶的 profiles（1 次查詢取代 N 次，排除已停用/已刪除帳號）
    # 一併計算與瀏覽者的距離（與探索卡片同一套球面算法）；瀏覽者未設定位置時距離為 None
    if viewer_profile is not None and viewer_profile.location is not None:
        distance_col = (
            func.ST_Distance(Profile.location, viewer_profile.location, True) / 1000
        ).label("distance_km")
    else:
        distance_col = null().label("distance_km")
    profiles_result = await db.execute(
        select(Profile, distance_col)
        .join(User, Profile.user_id == User.id)
        .options(
            selectinload(Profile.user),
            selectinload(Profile.photos),
            selectinload(Profile.interests),
        )
        .where(and_(Profile.user_id.in_(matched_user_ids), User.is_active.is_(True)))
    )
    profiles_by_user_id = {
        profile.user_id: (profile, distance_km) for profile, distance_km in profiles_result.all()
    }

    # 批次查詢 2：所有未讀訊息數（1 次查詢取代 N 次）
    unread_counts_result = await db.execute(
        select(Message.match_id, func.count(Message.id).label("count"))
        .where(
            and_(
                Message.match_id.in_(match_ids),
                Message.sender_id.in_(matched_user_ids),
                Message.is_read.is_(None),
                Message.deleted_at.is_(None),
            )
        )
        .group_by(Message.match_id)
    )
    unread_counts_by_match = {row.match_id: row.count for row in unread_counts_result.all()}

    # 組裝回應
    today = datetime.today().date()
    match_summaries = []

    for match in matches:
        # 取得配對對象的 user_id
        matched_user_id = match.user2_id if match.user1_id == current_user.id else match.user1_id

        # 從批次載入的數據中獲取
        matched_profile, distance_km = profiles_by_user_id.get(matched_user_id, (None, None))

        if not matched_profile:
            continue

        # 計算年齡
        age = relativedelta(today, matched_profile.user.date_of_birth).years

        # 取得興趣和照片（僅公開可見照片，排除審核駁回）
        interests = [interest.name for interest in matched_profile.interests]
        photos = [photo.url for photo in matched_profile.public_photos]

        # 建立 ProfileCard
        profile_card = ProfileCard(
            user_id=matched_profile.user_id,
            display_name=matched_profile.display_name,
            age=age,
            gender=matched_profile.gender,
            bio=matched_profile.bio,
            location_name=matched_profile.location_name,
            distance_km=round(distance_km, 1) if distance_km is not None else None,
            interests=interests,
            common_interests=compute_common_interests(viewer_interests, interests),
            photos=photos,
            last_active=matched_profile.last_active,
        )

        # 從批次載入的數據中獲取未讀數
        unread_count = unread_counts_by_match.get(match.id, 0)

        match_summary = MatchSummary(
            match_id=match.id,
            matched_user=profile_card,
            matched_at=match.matched_at,
            unread_count=unread_count,
        )

        match_summaries.append(match_summary)

    return match_summaries


@router.delete("/unmatch/{match_id}", response_model=UnmatchResponse)
async def unmatch(
    match_id: uuid.UUID,
    current_user: User = Depends(get_current_verified_user),
    db: AsyncSession = Depends(get_db),
):
    """
    取消配對

    - 將配對狀態設為 UNMATCHED
    - 記錄取消者和取消時間
    """
    # 查詢配對
    result = await db.execute(
        select(Match).where(
            and_(
                Match.id == match_id,
                or_(Match.user1_id == current_user.id, Match.user2_id == current_user.id),
                Match.status == "ACTIVE",
            )
        )
    )
    match = result.scalar_one_or_none()

    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="配對不存在或已取消")

    # 更新配對狀態
    match.status = "UNMATCHED"
    match.unmatched_at = func.now()
    match.unmatched_by = current_user.id

    await db.commit()

    return {"message": "已取消配對"}
