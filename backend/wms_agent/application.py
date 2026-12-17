"""HTTP 应用入口，具体对象装配由 bootstrap 负责。"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from wms_agent.api.router import router
from wms_agent.bootstrap import RuntimeFactory, create_lifespan, create_runtime
from wms_agent.config import Settings, load_settings


def create_app(settings: Settings | None = None, *, runtime_factory: RuntimeFactory = create_runtime) -> FastAPI:
    settings = settings if settings is not None else load_settings()
    app = FastAPI(title="Warehouse Agent", version="3.0.0",
                  lifespan=create_lifespan(settings, runtime_factory))

    if settings.jwt_key:
        from wms_agent.security.identity import install_identity
        from .api.monitoring import install_monitoring_routes
        install_identity(app, settings)
        install_monitoring_routes(app)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

    if settings.dev_auth_enabled:
        from wms_agent.development.dev_context import install_dev_context
        install_dev_context(app, settings)
    from wms_agent.observability.middleware import install_monitor
    install_monitor(app)
    app.include_router(router)
    if runtime_factory is not create_runtime:
        # Legacy test harnesses inject a non-production runtime.
        from wms_agent.apps.warehouse.api.freeze_inventory_controller import router as fixture_router
        app.include_router(fixture_router)

    return app


app = create_app()
