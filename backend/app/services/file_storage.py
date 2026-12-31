"""本地檔案儲存服務"""

import asyncio
import io
import logging
import shutil
import uuid
import warnings
from pathlib import Path

from PIL import Image, ImageOps

from app.core.config import settings

logger = logging.getLogger(__name__)

# 支援的圖片格式
ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}
ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/gif", "image/webp"}

# 實際允許的圖片格式（由 PIL 從檔案內容判斷，不信任 Content-Type）
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "GIF", "WEBP"}

# 縮圖尺寸
THUMBNAIL_SIZE = (200, 200)
# 主圖最大尺寸
MAX_IMAGE_SIZE = (1200, 1200)
# 允許解碼的最大像素數（5,000 萬像素）。高壓縮比的圖片幾十 KB 就能宣稱上億像素，
# 解碼時會吃掉數百 MB 記憶體；這個上限已涵蓋一般手機相機的最高解析度
MAX_IMAGE_PIXELS = 50_000_000


class InvalidImageError(ValueError):
    """上傳內容不是可接受的圖片；訊息可直接回給用戶"""


def inspect_image(file_content: bytes) -> str:
    """檢查上傳內容是否為可接受的圖片，回傳 PIL 偵測到的格式

    - 格式由檔案內容判斷（防止偽造 Content-Type）
    - 尺寸在解碼前檢查（Image.open 只讀檔頭），擋下解壓縮炸彈
    - verify() 檢查檔案結構完整

    Raises:
        InvalidImageError: 不是有效圖片、格式不支援或尺寸過大
    """
    try:
        with warnings.catch_warnings():
            # 超過 PIL 預設門檻時只會發警告，這裡一律視為錯誤
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            img = Image.open(io.BytesIO(file_content))
            image_format = img.format
            width, height = img.size
            if image_format not in ALLOWED_IMAGE_FORMATS:
                raise InvalidImageError("無效的圖片格式")
            if width * height > MAX_IMAGE_PIXELS:
                raise InvalidImageError("圖片尺寸過大")
            img.verify()
    except InvalidImageError:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
        raise InvalidImageError("圖片尺寸過大") from e
    except (OSError, ValueError, SyntaxError) as e:
        raise InvalidImageError("無效的圖片檔案，請上傳有效的圖片") from e
    return image_format


def _to_rgb(img: Image.Image) -> Image.Image:
    """轉成 JPEG 可儲存的 RGB 模式

    除了常見的 RGBA / P，灰階含透明（LA）、16-bit（I;16）等模式也無法直接存成 JPEG。
    """
    if img.mode == "RGB":
        return img
    if img.mode in ("I", "I;16", "I;16B", "I;16L", "F"):
        # 高位元深度灰階：依實際值域線性縮放到 0-255，直接 convert 會被截斷成全白
        img = img.convert("F")
        low, high = img.getextrema()
        scale = 255.0 / (high - low) if high > low else 1.0
        img = img.point(lambda value: value * scale - low * scale).convert("L")
    return img.convert("RGB")


class FileStorageService:
    """本地檔案儲存服務"""

    def __init__(self):
        """初始化儲存服務，建立上傳目錄"""
        self.upload_dir = Path(settings.UPLOAD_DIR)
        self.photos_dir = self.upload_dir / "photos"
        self.chat_dir = self.upload_dir / "chat"
        # 隔離目錄必須在 /uploads 靜態掛載之外，駁回照片搬入後即不對外服務，
        # 僅供管理員審閱申訴（見 api/photo_moderation.py 的 quarantine 端點）
        self.quarantine_dir = self.upload_dir.parent / f"{self.upload_dir.name}_quarantine"
        self._ensure_directories()

    def _ensure_directories(self):
        """確保上傳目錄存在"""
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.photos_dir.mkdir(parents=True, exist_ok=True)
        self.chat_dir.mkdir(parents=True, exist_ok=True)
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)

    def _url_to_relative_path(self, photo_url: str) -> str:
        """將 /uploads/... URL 轉為相對於上傳根目錄的路徑"""
        relative_path = photo_url.lstrip("/")
        if relative_path.startswith("uploads/"):
            relative_path = relative_path[8:]  # 移除 "uploads/"
        return relative_path

    def _get_user_photo_dir(self, user_id: str) -> Path:
        """取得使用者照片目錄"""
        user_dir = self.photos_dir / str(user_id)
        user_dir.mkdir(parents=True, exist_ok=True)
        return user_dir

    def _get_chat_image_dir(self, match_id: str) -> Path:
        """取得聊天圖片目錄"""
        chat_image_dir = self.chat_dir / str(match_id)
        chat_image_dir.mkdir(parents=True, exist_ok=True)
        return chat_image_dir

    def _get_file_extension(self, filename: str, content_type: str) -> str:
        """取得檔案副檔名"""
        # 優先從 content_type 判斷
        mime_to_ext = {
            "image/jpeg": "jpg",
            "image/png": "png",
            "image/gif": "gif",
            "image/webp": "webp",
        }
        if content_type in mime_to_ext:
            return mime_to_ext[content_type]

        # 從檔名取得
        if filename and "." in filename:
            ext = filename.rsplit(".", 1)[1].lower()
            if ext in ALLOWED_EXTENSIONS:
                return ext

        # 預設使用 jpg
        return "jpg"

    def _process_image(self, file_content: bytes, max_size: tuple[int, int]) -> bytes:
        """
        處理圖片：調整大小並壓縮

        重新編碼會去除所有 EXIF 元資料（GPS、設備資訊等，隱私保護），
        因此需先套用 EXIF Orientation，避免手機照片方向錯誤。

        Args:
            file_content: 原始檔案內容
            max_size: 最大尺寸 (width, height)

        Returns:
            處理後的圖片內容
        """
        img = Image.open(io.BytesIO(file_content))

        # 套用 EXIF Orientation（去除 EXIF 前必須先轉正）
        img = ImageOps.exif_transpose(img)

        # 轉換為 RGB（處理 RGBA 或其他模式）
        img = _to_rgb(img)

        # 調整大小（保持比例）
        img.thumbnail(max_size, Image.Resampling.LANCZOS)

        # 儲存到記憶體
        output = io.BytesIO()
        img.save(output, format="JPEG", quality=85, optimize=True)
        output.seek(0)

        return output.read()

    def _create_thumbnail(self, file_content: bytes) -> bytes:
        """
        建立縮圖

        Args:
            file_content: 原始檔案內容

        Returns:
            縮圖內容
        """
        img = Image.open(io.BytesIO(file_content))

        # 套用 EXIF Orientation（去除 EXIF 前必須先轉正）
        img = ImageOps.exif_transpose(img)

        # 轉換為 RGB
        img = _to_rgb(img)

        # 建立縮圖（裁切為正方形）
        width, height = img.size
        min_dim = min(width, height)

        # 從中心裁切
        left = (width - min_dim) // 2
        top = (height - min_dim) // 2
        right = left + min_dim
        bottom = top + min_dim

        img = img.crop((left, top, right, bottom))
        img.thumbnail(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)

        # 儲存到記憶體
        output = io.BytesIO()
        img.save(output, format="JPEG", quality=80, optimize=True)
        output.seek(0)

        return output.read()

    async def save_photo(
        self,
        user_id: str,
        file_content: bytes,
        filename: str,
        content_type: str,
    ) -> tuple[str, str, str]:
        """儲存照片及縮圖（見 _save_photo_sync）

        圖片解碼、縮放、壓縮都是同步的 CPU 運算（一張 1200 萬像素照片約數百毫秒），
        放到執行緒執行，避免期間卡住 event loop 上的其他請求。
        """
        return await asyncio.to_thread(
            self._save_photo_sync, user_id, file_content, filename, content_type
        )

    def _save_photo_sync(
        self,
        user_id: str,
        file_content: bytes,
        filename: str,
        content_type: str,
    ) -> tuple[str, str, str]:
        """
        儲存照片及縮圖

        Args:
            user_id: 使用者 ID
            file_content: 檔案內容
            filename: 原始檔名
            content_type: MIME 類型

        Returns:
            Tuple[photo_id, photo_url, thumbnail_url]
        """
        # 產生唯一 ID
        photo_id = str(uuid.uuid4())

        # 取得使用者目錄
        user_dir = self._get_user_photo_dir(user_id)

        # 處理主圖
        processed_image = self._process_image(file_content, MAX_IMAGE_SIZE)
        photo_filename = f"{photo_id}.jpg"
        photo_path = user_dir / photo_filename

        # 建立縮圖
        thumbnail_content = self._create_thumbnail(file_content)
        thumbnail_filename = f"{photo_id}_thumb.jpg"
        thumbnail_path = user_dir / thumbnail_filename

        # 寫入檔案
        try:
            with open(photo_path, "wb") as f:
                f.write(processed_image)

            with open(thumbnail_path, "wb") as f:
                f.write(thumbnail_content)

            logger.info(f"Photo saved: {photo_path}")

        except Exception as e:
            # 清理失敗的檔案
            if photo_path.exists():
                photo_path.unlink()
            if thumbnail_path.exists():
                thumbnail_path.unlink()
            logger.error(f"Failed to save photo: {e}")
            raise

        # 回傳 URL 路徑
        photo_url = f"/uploads/photos/{user_id}/{photo_filename}"
        thumbnail_url = f"/uploads/photos/{user_id}/{thumbnail_filename}"

        return photo_id, photo_url, thumbnail_url

    async def delete_photo(self, photo_url: str) -> bool:
        """
        刪除照片及其縮圖

        Args:
            photo_url: 照片 URL 路徑

        Returns:
            是否刪除成功
        """
        if not photo_url:
            return False

        try:
            photo_path = self.upload_dir / self._url_to_relative_path(photo_url)

            # 刪除主圖
            if photo_path.exists():
                photo_path.unlink()
                logger.info(f"Deleted photo: {photo_path}")
            else:
                logger.warning(f"Photo not found: {photo_path}")
                return False

            # 刪除縮圖（如果原本不是縮圖的話）
            if "_thumb" not in photo_path.stem:
                thumbnail_path = photo_path.with_name(
                    photo_path.stem + "_thumb" + photo_path.suffix
                )
                if thumbnail_path.exists():
                    thumbnail_path.unlink()
                    logger.info(f"Deleted thumbnail: {thumbnail_path}")

            return True

        except Exception as e:
            logger.error(f"Failed to delete photo {photo_url}: {e}")
            return False

    async def quarantine_photo(self, photo_url: str) -> bool:
        """
        將照片及縮圖移入隔離目錄（駁回下架，保留供申訴審閱）

        Args:
            photo_url: 照片 URL 路徑

        Returns:
            是否搬移成功
        """
        if not photo_url:
            return False

        try:
            relative_path = self._url_to_relative_path(photo_url)
            photo_path = self.upload_dir / relative_path
            dest_path = self.quarantine_dir / relative_path

            if not photo_path.exists():
                logger.warning(f"Photo not found for quarantine: {photo_path}")
                return False

            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(photo_path), str(dest_path))
            logger.info(f"Quarantined photo: {photo_path} -> {dest_path}")

            # 縮圖一併隔離
            if "_thumb" not in photo_path.stem:
                thumbnail_path = photo_path.with_name(
                    photo_path.stem + "_thumb" + photo_path.suffix
                )
                if thumbnail_path.exists():
                    shutil.move(str(thumbnail_path), str(dest_path.parent / thumbnail_path.name))

            return True

        except Exception as e:
            logger.error(f"Failed to quarantine photo {photo_url}: {e}")
            return False

    async def restore_photo(self, photo_url: str) -> bool:
        """
        將隔離中的照片及縮圖搬回上傳目錄（申訴通過重新上架）

        Args:
            photo_url: 原照片 URL 路徑

        Returns:
            是否搬回成功
        """
        quarantined_path = self.get_quarantined_path(photo_url)
        if quarantined_path is None:
            logger.warning(f"Quarantined photo not found for restore: {photo_url}")
            return False

        try:
            dest_path = self.upload_dir / self._url_to_relative_path(photo_url)
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(quarantined_path), str(dest_path))
            logger.info(f"Restored photo: {quarantined_path} -> {dest_path}")

            # 縮圖一併搬回
            thumbnail_path = quarantined_path.with_name(
                quarantined_path.stem + "_thumb" + quarantined_path.suffix
            )
            if thumbnail_path.exists():
                shutil.move(str(thumbnail_path), str(dest_path.parent / thumbnail_path.name))

            return True

        except Exception as e:
            logger.error(f"Failed to restore photo {photo_url}: {e}")
            return False

    def get_quarantined_path(self, photo_url: str) -> Path | None:
        """
        取得隔離中照片的實體路徑

        Args:
            photo_url: 原照片 URL 路徑

        Returns:
            實體路徑；檔案不存在或路徑逸出隔離目錄時回傳 None
        """
        if not photo_url:
            return None

        path = (self.quarantine_dir / self._url_to_relative_path(photo_url)).resolve()

        # 防止路徑穿越（URL 可能來自用戶提交的申訴內容）
        if not path.is_relative_to(self.quarantine_dir.resolve()):
            logger.warning(f"Quarantine path traversal blocked: {photo_url}")
            return None

        return path if path.is_file() else None

    def delete_quarantined_photo(self, photo_url: str) -> None:
        """申訴審結後清除隔離檔案（含縮圖）"""
        path = self.get_quarantined_path(photo_url)
        if path is None:
            return

        path.unlink(missing_ok=True)
        thumbnail_path = path.with_name(path.stem + "_thumb" + path.suffix)
        thumbnail_path.unlink(missing_ok=True)
        logger.info(f"Purged quarantined photo: {path}")

    def delete_user_photo_dir(self, user_id: str) -> None:
        """刪除使用者整個照片目錄（含縮圖、孤兒檔案與隔離區檔案，刪除帳號時使用）"""
        shutil.rmtree(self.photos_dir / str(user_id), ignore_errors=True)
        shutil.rmtree(self.quarantine_dir / "photos" / str(user_id), ignore_errors=True)
        logger.info(f"Deleted photo directory for user {user_id}")

    def delete_chat_image_dir(self, match_id: str) -> None:
        """刪除聊天圖片目錄（刪除帳號清理配對時使用）"""
        shutil.rmtree(self.chat_dir / str(match_id), ignore_errors=True)
        logger.info(f"Deleted chat image directory for match {match_id}")

    def validate_image(self, content_type: str, file_size: int) -> str | None:
        """
        驗證圖片

        Args:
            content_type: MIME 類型
            file_size: 檔案大小

        Returns:
            錯誤訊息，None 表示通過驗證
        """
        if content_type not in ALLOWED_MIME_TYPES:
            return f"不支援的圖片格式，僅支援: {', '.join(ALLOWED_EXTENSIONS)}"

        if file_size > settings.MAX_UPLOAD_SIZE:
            max_mb = settings.MAX_UPLOAD_SIZE / 1024 / 1024
            return f"檔案過大，最大允許 {max_mb:.0f}MB"

        if file_size == 0:
            return "檔案不能為空"

        return None

    def _process_gif_thumbnail(self, file_content: bytes) -> bytes:
        """
        建立 GIF 縮圖（使用第一幀）

        Args:
            file_content: 原始 GIF 檔案內容

        Returns:
            縮圖內容（JPEG 格式）
        """
        img = Image.open(io.BytesIO(file_content))

        # 取得第一幀
        if hasattr(img, "n_frames") and img.n_frames > 1:
            img.seek(0)

        # 轉換為 RGB
        img = _to_rgb(img)

        # 建立縮圖（裁切為正方形）
        width, height = img.size
        min_dim = min(width, height)

        # 從中心裁切
        left = (width - min_dim) // 2
        top = (height - min_dim) // 2
        right = left + min_dim
        bottom = top + min_dim

        img = img.crop((left, top, right, bottom))
        img.thumbnail(THUMBNAIL_SIZE, Image.Resampling.LANCZOS)

        # 儲存到記憶體
        output = io.BytesIO()
        img.save(output, format="JPEG", quality=80, optimize=True)
        output.seek(0)

        return output.read()

    async def save_chat_image(
        self,
        match_id: str,
        user_id: str,
        file_content: bytes,
        filename: str,
        content_type: str,
    ) -> tuple[str, str, str, int, int, bool]:
        """儲存聊天圖片及縮圖（見 _save_chat_image_sync；同步運算放到執行緒執行）"""
        return await asyncio.to_thread(
            self._save_chat_image_sync, match_id, user_id, file_content, filename, content_type
        )

    def _save_chat_image_sync(
        self,
        match_id: str,
        user_id: str,
        file_content: bytes,
        filename: str,
        content_type: str,
    ) -> tuple[str, str, str, int, int, bool]:
        """
        儲存聊天圖片及縮圖

        Args:
            match_id: 配對 ID
            user_id: 使用者 ID
            file_content: 檔案內容
            filename: 原始檔名
            content_type: MIME 類型

        Returns:
            Tuple[image_id, image_url, thumbnail_url, width, height, is_gif]
        """
        # 產生唯一 ID
        image_id = str(uuid.uuid4())

        # 取得聊天圖片目錄
        chat_image_dir = self._get_chat_image_dir(match_id)

        # 取得原始圖片尺寸（先套用 EXIF Orientation，與處理後的實際尺寸一致）
        img = Image.open(io.BytesIO(file_content))

        # 是否為 GIF 以實際格式為準：GIF 會原檔落地，若照 Content-Type 判斷，
        # 宣稱 image/gif 就能讓任何格式的檔案不經重新編碼直接存進來
        is_gif = img.format == "GIF"
        if not is_gif:
            img = ImageOps.exif_transpose(img)
        original_width, original_height = img.size

        if is_gif:
            # GIF 保持原格式
            image_filename = f"{image_id}.gif"
            image_path = chat_image_dir / image_filename

            # 縮圖使用第一幀
            thumbnail_content = self._process_gif_thumbnail(file_content)
            thumbnail_filename = f"{image_id}_thumb.jpg"
            thumbnail_path = chat_image_dir / thumbnail_filename

            # 寫入檔案
            try:
                with open(image_path, "wb") as f:
                    f.write(file_content)

                with open(thumbnail_path, "wb") as f:
                    f.write(thumbnail_content)

                logger.info(f"Chat GIF saved: {image_path}")

            except Exception as e:
                # 清理失敗的檔案
                if image_path.exists():
                    image_path.unlink()
                if thumbnail_path.exists():
                    thumbnail_path.unlink()
                logger.error(f"Failed to save chat GIF: {e}")
                raise

        else:
            # 一般圖片處理
            processed_image = self._process_image(file_content, MAX_IMAGE_SIZE)
            image_filename = f"{image_id}.jpg"
            image_path = chat_image_dir / image_filename

            # 建立縮圖
            thumbnail_content = self._create_thumbnail(file_content)
            thumbnail_filename = f"{image_id}_thumb.jpg"
            thumbnail_path = chat_image_dir / thumbnail_filename

            # 寫入檔案
            try:
                with open(image_path, "wb") as f:
                    f.write(processed_image)

                with open(thumbnail_path, "wb") as f:
                    f.write(thumbnail_content)

                logger.info(f"Chat image saved: {image_path}")

            except Exception as e:
                # 清理失敗的檔案
                if image_path.exists():
                    image_path.unlink()
                if thumbnail_path.exists():
                    thumbnail_path.unlink()
                logger.error(f"Failed to save chat image: {e}")
                raise

        # 回傳 URL 路徑
        image_url = f"/uploads/chat/{match_id}/{image_filename}"
        thumbnail_url = f"/uploads/chat/{match_id}/{thumbnail_filename}"

        return image_id, image_url, thumbnail_url, original_width, original_height, is_gif


# 建立單例
file_storage = FileStorageService()
