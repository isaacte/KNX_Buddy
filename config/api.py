"""NinjaAPI raíz (`/api/v1/`). Cada app aporta su router; la documentación está en `/api/v1/docs`."""

from ninja import NinjaAPI

from apps.catalog.api import router as catalog_router
from apps.design.api import router as design_router
from apps.simulator.api import router as sim_router

api = NinjaAPI(title="KNX Buddy API", version="1", urls_namespace="api-v1")


@api.get("/health", tags=["sistema"])
def health(request):
    return {"status": "ok"}


api.add_router("/catalog", catalog_router)
api.add_router("/", design_router)
api.add_router("/sim", sim_router)  # Fase 2: montado pero vacío
