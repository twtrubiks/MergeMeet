"""登入工作階段撤銷

改密碼、重置密碼、停權、刪除帳號時，讓該用戶在所有裝置上的登入狀態一起失效。
"""

from app.services.token_invalidator import TokenInvalidator
from app.websocket.manager import manager


async def revoke_all_sessions(user_id: str) -> None:
    """使該用戶所有 Token 失效，並斷開所有 WebSocket 連接

    - Access / Refresh Token：之後的 API 請求與換發都會被拒絕
    - WebSocket：只在連線時驗證 Token，所以既有連接必須主動斷開；
      關閉碼 1008 讓前端辨識為認證失效而非一般斷線
    """
    await TokenInvalidator.invalidate_all_tokens(user_id)
    await manager.disconnect(user_id, code=1008, reason="Session revoked")
