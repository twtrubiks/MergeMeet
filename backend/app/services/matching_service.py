"""配對推薦服務"""

import uuid
from datetime import UTC, datetime, timedelta

from dateutil.relativedelta import relativedelta
from geoalchemy2.functions import ST_DWithin
from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    desc,
    exists,
    func,
    literal,
    or_,
    select,
    union_all,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.match import BlockedUser, Like, Match, Pass
from app.models.profile import Photo, Profile, profile_interests
from app.models.user import User
from app.schemas.discovery import ExpandSuggestion, ProfileCard

# 配對分數最低門檻（低於此分數的用戶不會出現在探索列表）
MIN_MATCH_SCORE = 15.0

# 「已喜歡我」的候選人排序加權（只影響排序，不寫進回傳的 match_score）
# 把註定會成的配對推前，但採保守加分而非強制置頂，避免低品質暗戀者洗版整個卡堆
LIKED_ME_SORT_BONUS = 15.0

# 空池放寬建議的邊界（與 schemas/profile.py 的偏好驗證範圍一致）
MAX_DISTANCE_KM = 500
MIN_AGE = 18
MAX_AGE = 99
AGE_EXPAND_STEP = 5


def compute_common_interests(
    viewer_interests: list[str], candidate_interests: list[str]
) -> list[str]:
    """取出雙方共同興趣，依候選人興趣順序輸出（去重）

    與 calculate_match_score 內的交集邏輯一致，但獨立成純函式
    以免更動既有評分函式簽名；回傳 list 而非 set 是為了輸出順序穩定。

    探索候選人（browse_candidates）與配對列表（get_matches）共用，故為公開函式。
    """
    viewer_set = set(viewer_interests)
    seen: set[str] = set()
    common: list[str] = []
    for name in candidate_interests:
        if name in viewer_set and name not in seen:
            seen.add(name)
            common.append(name)
    return common


def _calculate_distance_score(distance_km: float) -> float:
    """計算距離分數（最高 20 分）

    Args:
        distance_km: 距離（公里）

    Returns:
        距離分數
    """
    if distance_km < 5:
        return 20
    if distance_km < 10:
        return 15
    if distance_km < 25:
        return 10
    if distance_km < 50:
        return 5
    return 0


def _calculate_activity_score(last_active) -> float:
    """計算活躍度分數（最高 20 分）

    Args:
        last_active: 最後活躍時間

    Returns:
        活躍度分數
    """
    if not last_active:
        return 0

    if isinstance(last_active, str):
        last_active = datetime.fromisoformat(last_active)  # Python 3.11+ 已支援 "Z" 結尾

    hours_ago = (datetime.now(UTC) - last_active).total_seconds() / 3600

    if hours_ago < 1:
        return 20
    if hours_ago < 24:
        return 15
    if hours_ago < 72:
        return 10
    if hours_ago < 168:  # 7天
        return 5
    return 0


def _calculate_completeness_score(candidate: dict) -> float:
    """計算檔案完整度分數（最高 5 分）

    權重調整：原 10 分改為 5 分，騰出 5 分給信任分數

    Args:
        candidate: 候選人資料

    Returns:
        完整度分數
    """
    score = 0.0
    # 照片：每張 0.5 分，最多 3 分
    photo_count = candidate.get("photo_count", 0)
    score += min(photo_count * 0.5, 3)
    # 自我介紹：2 分
    if candidate.get("bio"):
        score += 2
    return score


def _calculate_trust_score_weight(trust_score: int) -> float:
    """計算信任分數權重（最高 5 分）

    信任分數映射：
    - trust_score >= 70: 5 分（高度信任）
    - trust_score >= 50: 4 分（正常）
    - trust_score >= 30: 2.5 分（需關注）
    - trust_score >= 20: 1 分（受限）
    - trust_score < 20: 0 分（高度可疑）

    Args:
        trust_score: 用戶信任分數 (0-100)

    Returns:
        信任權重分數
    """
    if trust_score >= 70:
        return 5.0
    if trust_score >= 50:
        return 4.0
    if trust_score >= 30:
        return 2.5
    if trust_score >= 20:
        return 1.0
    return 0.0


class MatchingService:
    """配對推薦服務"""

    def calculate_match_score(self, user_profile: dict, candidate: dict) -> float:
        """
        計算配對分數

        評分因素（總分 100 分）:
        - 興趣匹配: 50 分 (每個共同興趣 10 分)
        - 距離: 20 分
        - 活躍度: 20 分
        - 檔案完整度: 5 分（原 10 分）
        - 信任分數: 5 分（新增）

        Args:
            user_profile: 當前用戶的檔案資料
            candidate: 候選人的檔案資料

        Returns:
            配對分數 (0-100)
        """
        score = 0.0

        # 1. 興趣匹配（最高 50 分）
        user_interests = set(user_profile.get("interests", []))
        candidate_interests = set(candidate.get("interests", []))
        common_interests = user_interests & candidate_interests
        score += min(len(common_interests) * 10, 50)

        # 2. 距離因素（最高 20 分）
        score += _calculate_distance_score(candidate.get("distance_km", 999))

        # 3. 活躍度（最高 20 分）
        score += _calculate_activity_score(candidate.get("last_active"))

        # 4. 檔案完整度（最高 5 分）
        score += _calculate_completeness_score(candidate)

        # 5. 信任分數（最高 5 分）
        trust_score = candidate.get("trust_score", 50)  # 預設 50 分
        score += _calculate_trust_score_weight(trust_score)

        return min(score, 100)

    def _candidate_query(
        self,
        viewer_id: uuid.UUID,
        my_profile: Profile,
        *,
        min_age: int,
        max_age: int,
        max_distance_km: int,
    ) -> Select:
        """建立候選人篩選查詢（browse 與空池放寬建議共用，確保條件不漂移）

        條件：可見、完整、啟用、年齡區間、距離內、性別偏好，
        並排除已喜歡、已配對、已封鎖（雙向）、24h 內跳過的用戶。

        偏好是雙向的：除了「對方符合我的偏好」，也要「我符合對方的偏好」
        （年齡、性別）。否則推薦出來的人根本不會看到我，喜歡了也不可能配對，
        白白消耗每日喜歡次數。已經喜歡我的人不受此限——對方已經用行動表態。
        距離不做反向檢查：對方的距離上限較小時，我放寬自己的距離仍應該看得到對方。

        回傳 ``select(Profile)``，呼叫端可再 ``add_columns`` / ``options`` / ``order_by``，
        或包成 subquery 做 count。
        """
        today = datetime.now(UTC).date()
        max_birth_date = today - relativedelta(years=min_age)
        min_birth_date = today - relativedelta(years=max_age + 1)

        query = (
            select(Profile)
            .join(User, Profile.user_id == User.id)
            .where(
                and_(
                    Profile.user_id != viewer_id,
                    Profile.is_visible.is_(True),
                    Profile.is_complete.is_(True),
                    User.is_active.is_(True),
                    # 年齡篩選：生日恰為 min_birth_date 者今天滿 max_age + 1 歲，須排除
                    User.date_of_birth > min_birth_date,
                    User.date_of_birth <= max_birth_date,
                    # 距離篩選 (PostGIS)
                    ST_DWithin(
                        Profile.location,
                        my_profile.location,
                        max_distance_km * 1000,  # 轉換為公尺
                        True,  # use_spheroid=True，使用球面計算
                    ),
                )
            )
        )

        # 性別篩選
        gender_preference = my_profile.gender_preference
        if gender_preference and gender_preference != "all":
            if gender_preference == "both":
                query = query.where(Profile.gender.in_(["male", "female"]))
            else:
                query = query.where(Profile.gender == gender_preference)

        # 反向偏好：我也要符合對方的年齡、性別偏好（已喜歡我的人豁免）
        viewer_birth_date = select(User.date_of_birth).where(User.id == viewer_id).scalar_subquery()
        viewer_age = func.date_part("year", func.age(viewer_birth_date))
        candidate_gender_pref = func.coalesce(Profile.gender_preference, "all")
        accepts_viewer = and_(
            viewer_age >= func.coalesce(Profile.min_age_preference, 18),
            viewer_age <= func.coalesce(Profile.max_age_preference, 99),
            or_(
                candidate_gender_pref == "all",
                and_(
                    candidate_gender_pref == "both",
                    literal(my_profile.gender in ("male", "female")),
                ),
                candidate_gender_pref == my_profile.gender,
            ),
        )
        liked_viewer = exists(
            select(Like.id).where(
                Like.from_user_id == Profile.user_id, Like.to_user_id == viewer_id
            )
        )
        query = query.where(or_(liked_viewer, accepts_viewer))

        # 排除用戶：已喜歡、已配對、已封鎖（雙向）、24h 內跳過
        # 合併成一個 UNION 子查詢，只做一次 anti-join
        pass_cutoff = datetime.now(UTC) - timedelta(hours=24)
        excluded_users = union_all(
            # 已喜歡的用戶
            select(Like.to_user_id.label("user_id")).where(Like.from_user_id == viewer_id),
            # 已配對的用戶
            select(
                case((Match.user1_id == viewer_id, Match.user2_id), else_=Match.user1_id).label(
                    "user_id"
                )
            ).where(
                or_(Match.user1_id == viewer_id, Match.user2_id == viewer_id),
                Match.status == "ACTIVE",
            ),
            # 我封鎖的用戶
            select(BlockedUser.blocked_id.label("user_id")).where(
                BlockedUser.blocker_id == viewer_id
            ),
            # 封鎖我的用戶
            select(BlockedUser.blocker_id.label("user_id")).where(
                BlockedUser.blocked_id == viewer_id
            ),
            # 24h 內跳過的用戶
            select(Pass.to_user_id.label("user_id")).where(
                Pass.from_user_id == viewer_id,
                Pass.passed_at > pass_cutoff,
            ),
        ).subquery("excluded")
        return query.where(Profile.user_id.notin_(select(excluded_users.c.user_id)))

    def _match_score_sql(
        self, my_profile: Profile, distance_km: ColumnElement, now: datetime
    ) -> ColumnElement:
        """配對分數的 SQL 版本，供資料庫直接依分數排序

        規則必須與 ``calculate_match_score`` 完全一致（卡片顯示的分數由後者計算，
        tests/test_discovery.py 有逐項比對兩者的測試）。

        需搭配 ``_candidate_query``（已 join User）使用。
        """
        # 1. 興趣匹配：每個共同興趣 10 分，最高 50 分
        viewer_interest_ids = [interest.id for interest in my_profile.interests]
        if viewer_interest_ids:
            common_interests = (
                select(func.count())
                .select_from(profile_interests)
                .where(
                    profile_interests.c.profile_id == Profile.id,
                    profile_interests.c.interest_id.in_(viewer_interest_ids),
                )
                .correlate(Profile)
                .scalar_subquery()
            )
            interest_score = func.least(common_interests * 10, 50)
        else:
            interest_score = literal(0)

        # 2. 距離：最高 20 分
        distance_score = case(
            (distance_km < 5, 20),
            (distance_km < 10, 15),
            (distance_km < 25, 10),
            (distance_km < 50, 5),
            else_=0,
        )

        # 3. 活躍度：最高 20 分
        activity_score = case(
            (Profile.last_active.is_(None), 0),
            (Profile.last_active > now - timedelta(hours=1), 20),
            (Profile.last_active > now - timedelta(hours=24), 15),
            (Profile.last_active > now - timedelta(hours=72), 10),
            (Profile.last_active > now - timedelta(hours=168), 5),
            else_=0,
        )

        # 4. 檔案完整度：公開照片每張 0.5 分（最多 3 分）+ 自我介紹 2 分
        public_photo_count = (
            select(func.count())
            .select_from(Photo)
            .where(
                Photo.profile_id == Profile.id,
                Photo.moderation_status.is_distinct_from("REJECTED"),
            )
            .correlate(Profile)
            .scalar_subquery()
        )
        completeness_score = func.least(public_photo_count * 0.5, 3) + case(
            (func.coalesce(Profile.bio, "") != "", 2), else_=0
        )

        # 5. 信任分數：最高 5 分
        trust_weight = case(
            (User.trust_score >= 70, 5.0),
            (User.trust_score >= 50, 4.0),
            (User.trust_score >= 30, 2.5),
            (User.trust_score >= 20, 1.0),
            else_=0.0,
        )

        return func.least(
            interest_score + distance_score + activity_score + completeness_score + trust_weight,
            100,
        )

    async def browse_candidates(
        self,
        db: AsyncSession,
        viewer_id: uuid.UUID,
        my_profile: Profile,
        limit: int,
    ) -> list[ProfileCard]:
        """瀏覽可配對候選人

        依偏好設定（年齡、距離、性別）過濾，排除已喜歡、已配對、已封鎖（雙向）、
        24h 內跳過的用戶，由資料庫對「整個候選池」計分排序後取前 limit 筆。

        分數在 SQL 計算（_match_score_sql）：先依 user_id 分批撈、湊滿就停再排序的做法，
        排到的只是「前幾批裡的高分者」，user_id 較大的人即使最適合也很難曝光。

        「已喜歡我」的候選人優先曝光：豁免 MIN_MATCH_SCORE 門檻、排序加 LIKED_ME_SORT_BONUS。
        此訊號只用於排序，**不可**透過 ProfileCard 洩漏給前端。

        空池放寬：合格池（>= MIN_MATCH_SCORE）為空時，改回傳低分候選人，
        避免用戶撞上「沒有更多候選人」死路。門檻是內部實作細節，用戶無感，
        故不回報放寬狀態；距離／年齡等用戶自訂偏好則由 expand_suggestions 另行建議。

        Args:
            db: 資料庫 session
            viewer_id: 瀏覽者的 user_id
            my_profile: 瀏覽者的 Profile（需預先加載 interests）
            limit: 返回數量上限

        Returns:
            依配對分數排序（高到低）的 ProfileCard 列表
        """
        min_age = my_profile.min_age_preference or 18
        max_age = my_profile.max_age_preference or 99
        max_distance_km = my_profile.max_distance_km or 50

        now = datetime.now(UTC)
        today = now.date()

        # 計算距離（公里），同時作為卡片欄位與距離分數的來源，避免 N+1 查詢
        distance_km_expr = (
            func.ST_Distance(
                Profile.location,
                my_profile.location,
                True,  # use_spheroid=True
            )
            / 1000
        )

        liked_me = exists(
            select(Like.id).where(
                Like.from_user_id == Profile.user_id, Like.to_user_id == viewer_id
            )
        )
        score = self._match_score_sql(my_profile, distance_km_expr, now)
        # 合格：達門檻，或已喜歡我（配對必成，不該被門檻擋掉）
        qualified = case((or_(score >= MIN_MATCH_SCORE, liked_me), 1), else_=0).label("qualified")
        # 排序分數含 liked_me 加權；卡片的 match_score 維持真實分數
        sort_score = (score + case((liked_me, LIKED_ME_SORT_BONUS), else_=0)).label("sort_score")

        query = (
            self._candidate_query(
                viewer_id,
                my_profile,
                min_age=min_age,
                max_age=max_age,
                max_distance_km=max_distance_km,
            )
            .add_columns(distance_km_expr.label("distance_km"), qualified, sort_score)
            .options(
                selectinload(Profile.user),
                selectinload(Profile.photos),
                selectinload(Profile.interests),
            )
            # 合格者優先，其次依排序分數；user_id 作為同分時的穩定次序
            .order_by(desc(qualified), desc(sort_score), Profile.user_id)
            .limit(limit)
        )
        rows = (await db.execute(query)).all()

        # 合格池非空就只回傳合格者；為空才放寬門檻，回傳低分候選人
        if rows and rows[0].qualified:
            rows = [row for row in rows if row.qualified]

        # 瀏覽者資料（評分只用到興趣，偏好條件已在查詢中過濾）
        user_data = {"interests": [interest.name for interest in my_profile.interests]}

        cards: list[ProfileCard] = []
        for profile, distance_km, _qualified, _sort_score in rows:
            # 計算年齡
            age = relativedelta(today, profile.user.date_of_birth).years

            # 取得興趣標籤與照片（僅公開可見照片，排除審核駁回）
            interests = [interest.name for interest in profile.interests]
            photos = [photo.url for photo in profile.public_photos]

            # 卡片顯示的配對分數
            match_score = self.calculate_match_score(
                user_data,
                {
                    "interests": interests,
                    "distance_km": distance_km,
                    "last_active": profile.last_active,
                    "photo_count": len(photos),
                    "bio": profile.bio,
                    "trust_score": profile.user.trust_score,
                },
            )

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
                    common_interests=compute_common_interests(user_data["interests"], interests),
                    photos=photos,
                    match_score=round(match_score, 1),
                )
            )

        return cards

    async def expand_suggestions(
        self,
        db: AsyncSession,
        viewer_id: uuid.UUID,
        my_profile: Profile,
    ) -> list[ExpandSuggestion]:
        """空池時的偏好放寬建議

        分別試算「距離 ×2（上限 MAX_DISTANCE_KM）」與「年齡 ±AGE_EXPAND_STEP（18–99）」
        能多看到幾位候選人，只回傳有增加的建議。不自動修改偏好——
        放寬是用戶的決定，由前端一鍵套用。

        計數不套用 MIN_MATCH_SCORE（browse 已會在合格池空時放寬門檻）。
        """
        min_age = my_profile.min_age_preference or 18
        max_age = my_profile.max_age_preference or 99
        max_distance_km = my_profile.max_distance_km or 50

        async def _count(**prefs: int) -> int:
            subquery = self._candidate_query(viewer_id, my_profile, **prefs).subquery()
            return (await db.execute(select(func.count()).select_from(subquery))).scalar_one()

        current = await _count(min_age=min_age, max_age=max_age, max_distance_km=max_distance_km)
        suggestions: list[ExpandSuggestion] = []

        suggested_distance = min(max_distance_km * 2, MAX_DISTANCE_KM)
        if suggested_distance > max_distance_km:
            additional = (
                await _count(min_age=min_age, max_age=max_age, max_distance_km=suggested_distance)
                - current
            )
            if additional > 0:
                suggestions.append(
                    ExpandSuggestion(
                        type="distance",
                        current_max_distance_km=max_distance_km,
                        suggested_max_distance_km=suggested_distance,
                        additional_candidates=additional,
                    )
                )

        suggested_min_age = max(min_age - AGE_EXPAND_STEP, MIN_AGE)
        suggested_max_age = min(max_age + AGE_EXPAND_STEP, MAX_AGE)
        if (suggested_min_age, suggested_max_age) != (min_age, max_age):
            additional = (
                await _count(
                    min_age=suggested_min_age,
                    max_age=suggested_max_age,
                    max_distance_km=max_distance_km,
                )
                - current
            )
            if additional > 0:
                suggestions.append(
                    ExpandSuggestion(
                        type="age",
                        current_min_age=min_age,
                        current_max_age=max_age,
                        suggested_min_age=suggested_min_age,
                        suggested_max_age=suggested_max_age,
                        additional_candidates=additional,
                    )
                )

        return suggestions


# 單例模式
matching_service = MatchingService()
