"""NinjaAPI raíz (`/api/v1/`). Cada app aporta su router; la documentación está en `/api/v1/docs`."""

from django.core.exceptions import ValidationError
from ninja import NinjaAPI

from apps.catalog.api import router as catalog_router
from apps.design.api import router as design_router
from apps.panel.api import router as panel_router
from apps.simulator.api import router as sim_router

api = NinjaAPI(title="KNX Buddy API", version="1", urls_namespace="api-v1")


@api.exception_handler(ValidationError)
def domain_validation_error(request, exc: ValidationError):
    """Errores de dominio → 422 `{code, message, field, errors}` (PLAN.md §4) para mostrarlos en el canvas."""
    if hasattr(exc, "error_dict"):
        errors = {field: [str(m) for e in errs for m in e] for field, errs in exc.error_dict.items()}
    else:
        errors = {"__all__": [str(m) for m in exc.messages]}
    field = next(iter(errors))
    messages = [m for msgs in errors.values() for m in msgs]
    payload = {
        "code": "validation_error",
        "message": " ".join(messages),
        "field": None if field == "__all__" else field,
        "errors": errors,
    }
    return api.create_response(request, payload, status=422)


@api.get("/health", tags=["sistema"])
def health(request):
    return {"status": "ok"}


api.add_router("/catalog", catalog_router)
api.add_router("/", design_router)
api.add_router("/", panel_router)
api.add_router("/sim", sim_router)  # Fase 2: montado pero vacío
