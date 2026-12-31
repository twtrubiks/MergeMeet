"""建立體驗版示範資料（docker compose --profile demo 會自動執行）

建立內容：
- 興趣標籤（若尚未初始化）
- 示範帳號與管理員帳號（見 DEMO_EMAIL / ADMIN_EMAIL）
- 30 個假用戶，位置散布在大台北，含照片、興趣、自介
- 其中 5 人已喜歡示範帳號（「喜歡你」頁面有內容）
- 2 組已配對並附一段現成對話（「訊息」頁面有內容）

可重複執行：以 email 判斷，已存在的帳號與其資料一律不動。

⚠️ 示範帳號的密碼是公開的，僅供本機體驗；ENVIRONMENT=production 時拒絕執行。

手動執行：
    cd backend && python scripts/seed_demo.py
"""

import asyncio
import io
import random
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import redis.asyncio as aioredis
from geoalchemy2.functions import ST_MakePoint, ST_SetSRID
from PIL import Image, ImageDraw, ImageFilter
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.core.security import get_password_hash
from app.models.match import Like, Match, Message
from app.models.profile import InterestTag, Photo, Profile, check_profile_completeness
from app.models.user import User
from app.services.file_storage import file_storage
from scripts.init_interest_tags import DEFAULT_INTEREST_TAGS

DEMO_EMAIL = "demo@example.com"
DEMO_PASSWORD = "Demo1234"
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Admin1234"
FAKE_USER_PASSWORD = "Demo1234"
FAKE_USER_COUNT = 30
LIKES_DEMO_COUNT = 5  # 前幾位假用戶已喜歡示範帳號
MATCHED_COUNT = 2  # 接著幾位與示範帳號已配對

# 台北車站
BASE_LAT, BASE_LNG = 25.0478, 121.5170

FEMALE_NAMES = ["小晴", "語彤", "欣妤", "芷涵", "品妍", "詠晴", "宥蓁", "子涵",
                "思妤", "羽彤", "可馨", "沛珊", "郁婷", "家瑜", "雅筑"]  # fmt: skip
MALE_NAMES = ["承恩", "宇翔", "柏睿", "品睿", "冠廷", "彥廷", "子軒", "哲瑋",
              "俊宏", "家豪", "柏翰", "育誠", "信宏", "志偉", "建宏"]  # fmt: skip
DISTRICTS = ["台北市中正區", "台北市大安區", "台北市信義區", "台北市松山區", "台北市中山區",
             "台北市內湖區", "台北市士林區", "新北市板橋區", "新北市永和區", "新北市新店區"]  # fmt: skip
BIOS = [
    "週末喜歡往山裡跑，平日靠咖啡續命。想找個能一起慢慢散步聊天的人。",
    "工程師，下班後是業餘廚師。最近在練習做義大利麵，歡迎來當試吃員。",
    "喜歡看展、逛書店，也喜歡在家耍廢。希望認識聊得來的朋友。",
    "養了一隻很黏人的貓。興趣是拍照和找巷弄裡的小店。",
    "健身三年，但最愛的還是鹹酥雞。相信好好吃飯是很重要的事。",
    "在學吉他，目前只會四個和弦。喜歡現場演出和深夜的電台節目。",
    "旅行的時候不排行程，走到哪算哪。下一站想去花東。",
    "看電影會看到片尾字幕跑完的那種人。歡迎交換片單。",
    "喜歡露營和煮東西，覺得在戶外喝到的咖啡特別好喝。",
    "話不多但很會聽。想認識真誠、願意好好說話的人。",
]
PALETTES = [
    ((251, 113, 133), (253, 186, 116)),
    ((244, 114, 182), (192, 132, 252)),
    ((96, 165, 250), (129, 140, 248)),
    ((52, 211, 153), (45, 212, 191)),
    ((251, 146, 60), (250, 204, 21)),
    ((167, 139, 250), (244, 114, 182)),
]
CONVERSATIONS = [
    [
        (0, "嗨！看到你也喜歡露營，最近有去哪裡嗎？"),
        (1, "上個月去了武陵，晚上的星空超美"),
        (0, "好羨慕，我一直想去但訂不到營位"),
        (1, "平日比較好訂，下次可以揪一團"),
    ],
    [
        (1, "你的自介好有趣，真的只會四個和弦嗎"),
        (0, "現在進步到五個了 😆"),
        (1, "那可以彈給我聽了吧"),
    ],
]


def _make_avatar(seed: int) -> bytes:
    """產生一張漸層底的頭像剪影（不使用任何真人照片）"""
    rng = random.Random(seed)
    top, bottom = PALETTES[seed % len(PALETTES)]
    width, height = 800, 1000

    img = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(img)
    for y in range(height):
        t = y / (height - 1)
        draw.line(
            [(0, y), (width, y)],
            fill=tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3)),
        )

    # 柔和的光斑
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    for _ in range(4):
        cx, cy, r = rng.randint(0, width), rng.randint(0, height), rng.randint(120, 260)
        glow_draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 255, 255, 46))
    glow = glow.filter(ImageFilter.GaussianBlur(60))
    img.paste(glow, (0, 0), glow)

    # 頭與肩膀的剪影
    figure = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    figure_draw = ImageDraw.Draw(figure)
    figure_draw.ellipse([280, 250, 520, 490], fill=(255, 255, 255, 215))
    figure_draw.ellipse([140, 540, 660, 1240], fill=(255, 255, 255, 215))
    img.paste(figure, (0, 0), figure)

    output = io.BytesIO()
    img.save(output, format="JPEG", quality=88)
    return output.getvalue()


def _birthday(age: int, rng: random.Random) -> date:
    """回傳讓「今天的實歲」剛好是 age 的生日"""
    today = date.today()
    last_birthday = date(today.year - age, today.month, min(today.day, 28))
    return last_birthday - timedelta(days=rng.randint(1, 300))


async def _ensure_interest_tags(db) -> list[InterestTag]:
    tags = list((await db.execute(select(InterestTag))).scalars().all())
    if tags:
        return tags
    tags = [InterestTag(**data) for data in DEFAULT_INTEREST_TAGS]
    db.add_all(tags)
    await db.flush()
    print(f"  新增 {len(tags)} 個興趣標籤")
    return tags


async def _get_user(db, email: str) -> User | None:
    return (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()


async def _create_user_with_profile(
    db,
    *,
    email: str,
    password_hash: str,
    display_name: str,
    gender: str,
    age: int,
    bio: str,
    location_name: str,
    lat: float,
    lng: float,
    interests: list[InterestTag],
    avatar_seed: int,
    rng: random.Random,
    last_active: datetime,
    is_admin: bool = False,
) -> User:
    user = User(
        email=email,
        password_hash=password_hash,
        email_verified=True,
        date_of_birth=_birthday(age, rng),
        is_active=True,
        is_admin=is_admin,
    )
    db.add(user)
    await db.flush()

    profile = Profile(
        user_id=user.id,
        display_name=display_name,
        gender=gender,
        bio=bio,
        location=ST_SetSRID(ST_MakePoint(lng, lat), 4326),
        location_name=location_name,
        min_age_preference=18,
        max_age_preference=99,
        max_distance_km=50,
        gender_preference="all",
        is_visible=True,
        last_active=last_active,
    )
    profile.interests = interests
    db.add(profile)
    await db.flush()

    photo_id, url, thumbnail_url = await file_storage.save_photo(
        str(user.id), _make_avatar(avatar_seed), "avatar.jpg", "image/jpeg"
    )
    db.add(
        Photo(
            id=photo_id,
            profile_id=profile.id,
            url=url,
            thumbnail_url=thumbnail_url,
            display_order=0,
            is_profile_picture=True,
            mime_type="image/jpeg",
            moderation_status="APPROVED",
        )
    )
    await db.flush()

    profile = (
        await db.execute(
            select(Profile)
            .where(Profile.id == profile.id)
            .options(selectinload(Profile.photos), selectinload(Profile.interests))
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    profile.is_complete = check_profile_completeness(profile)
    return user


async def _clear_interest_tag_cache() -> None:
    client = None
    try:
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        keys = [key async for key in client.scan_iter(match="cache:interest_tags*")]
        if keys:
            await client.delete(*keys)
    except (aioredis.RedisError, ConnectionError, OSError):
        print("  ⚠️ 無法清除興趣標籤快取（Redis 未啟動？），最多 5 分鐘後自動更新")
    finally:
        if client:
            await client.aclose()


async def seed() -> None:
    if settings.ENVIRONMENT == "production":
        sys.exit("示範資料含公開密碼的帳號，ENVIRONMENT=production 時不可執行")

    rng = random.Random(20260101)
    now = datetime.now(UTC)
    created = 0

    async with AsyncSessionLocal() as db:
        tags = await _ensure_interest_tags(db)

        # 示範帳號
        demo = await _get_user(db, DEMO_EMAIL)
        if demo is None:
            demo = await _create_user_with_profile(
                db,
                email=DEMO_EMAIL,
                password_hash=get_password_hash(DEMO_PASSWORD),
                display_name="示範帳號",
                gender="prefer_not_to_say",
                age=28,
                bio="這是體驗用的示範帳號，歡迎到處點點看。",
                location_name="台北市中正區",
                lat=BASE_LAT,
                lng=BASE_LNG,
                interests=rng.sample(tags, 5),
                avatar_seed=0,
                rng=rng,
                last_active=now,
            )
            created += 1

        # 管理員（不建立個人檔案，不會出現在探索中）
        if await _get_user(db, ADMIN_EMAIL) is None:
            db.add(
                User(
                    email=ADMIN_EMAIL,
                    password_hash=get_password_hash(ADMIN_PASSWORD),
                    email_verified=True,
                    date_of_birth=date(1990, 1, 1),
                    is_active=True,
                    is_admin=True,
                )
            )
            created += 1

        # 假用戶
        fake_hash = get_password_hash(FAKE_USER_PASSWORD)
        fake_users: list[User | None] = []
        for index in range(FAKE_USER_COUNT):
            email = f"user{index + 1:02d}@example.com"
            if await _get_user(db, email) is not None:
                fake_users.append(None)  # 已存在：不再補喜歡／配對，避免重複
                continue
            is_female = index % 2 == 0
            names = FEMALE_NAMES if is_female else MALE_NAMES
            user = await _create_user_with_profile(
                db,
                email=email,
                password_hash=fake_hash,
                display_name=names[(index // 2) % len(names)],
                gender="female" if is_female else "male",
                age=rng.randint(22, 36),
                bio=BIOS[index % len(BIOS)],
                location_name=DISTRICTS[index % len(DISTRICTS)],
                lat=BASE_LAT + rng.uniform(-0.08, 0.08),
                lng=BASE_LNG + rng.uniform(-0.08, 0.08),
                interests=rng.sample(tags, rng.randint(3, 6)),
                avatar_seed=index + 1,
                rng=rng,
                last_active=now - timedelta(minutes=rng.randint(1, 60 * 48)),
            )
            fake_users.append(user)
            created += 1

        # 已喜歡示範帳號的人
        for user in fake_users[:LIKES_DEMO_COUNT]:
            if user is not None:
                db.add(Like(from_user_id=user.id, to_user_id=demo.id))

        # 已配對並有現成對話
        matched = fake_users[LIKES_DEMO_COUNT : LIKES_DEMO_COUNT + MATCHED_COUNT]
        for user, script in zip(matched, CONVERSATIONS, strict=False):
            if user is None:
                continue
            db.add_all(
                [
                    Like(from_user_id=user.id, to_user_id=demo.id),
                    Like(from_user_id=demo.id, to_user_id=user.id),
                ]
            )
            user1_id, user2_id = sorted([demo.id, user.id], key=str)
            match = Match(user1_id=user1_id, user2_id=user2_id, status="ACTIVE")
            db.add(match)
            await db.flush()
            start = now - timedelta(hours=3)
            for offset, (speaker, text) in enumerate(script):
                sent_at = start + timedelta(minutes=offset * 4)
                is_last = offset == len(script) - 1
                db.add(
                    Message(
                        match_id=match.id,
                        sender_id=demo.id if speaker == 0 else user.id,
                        content=text,
                        message_type="TEXT",
                        sent_at=sent_at,
                        # 對方傳來的最後一則留作未讀，登入後看得到未讀提示
                        is_read=None if (is_last and speaker == 1) else sent_at,
                    )
                )

        await db.commit()

    await _clear_interest_tag_cache()
    await engine.dispose()

    if created:
        print(f"✅ 示範資料建立完成（新增 {created} 個帳號）")
    else:
        print("✅ 示範資料已存在，未做任何變更")
    print(f"   示範帳號：{DEMO_EMAIL} / {DEMO_PASSWORD}")
    print(f"   管理員  ：{ADMIN_EMAIL} / {ADMIN_PASSWORD}")
    print("   ⚠️ 以上密碼為公開資訊，僅供本機體驗")


if __name__ == "__main__":
    asyncio.run(seed())
