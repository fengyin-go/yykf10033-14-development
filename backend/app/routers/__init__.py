"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import handover, resource

# handover 的固定前缀必须排在含 /api/{module} 的通用资源路由之前。
ROUTERS = [handover, resource]
