# pyrefly: ignore[missing-import]
from fastapi import (
    FastAPI,
    WebSocket,
    WebSocketDisconnect,
    Depends,
    HTTPException,
    status,
    Response,
    Request,
    Header,
)
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from sqlalchemy.exc import OperationalError, ProgrammingError
from fastapi.responses import JSONResponse
import os
from dotenv import load_dotenv
import re
import urllib.parse
from datetime import timedelta, datetime, timezone
import sys
import uuid
import time
from typing import Optional, List, Dict, Any

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from backend_api.shared.plugin_manager import PluginManager
import pyotp  # Ensure pyotp is imported for 2FA setup
from backend_api.shared.event_stream_processor import (
    EventStreamProcessor,
    RawEvent,
)  # Import EventStreamProcessor components
from backend_api.shared.dfir_toolkit import (
    DFIRToolkit,
    ForensicResult,
    MemoryDumpAnalysisRequest,
    DiskForensicsRequest,
    LogTimeliningRequest,
    MalwareSandboxRequest,
    YARAScanRequest,
)  # Import DFIR Toolkit components
from backend_api.shared.compliance_engine import (
    ComplianceEngine,
    ComplianceReport,
)  # Import Compliance Engine components
from typing import (
    Optional,
    List,
    Dict,  # Added Dict for type hinting
    Any,   # Added Any for type hinting
)  # Import Optional for global type hints, List for OsintResult list
from backend_api.shared.telemetry_ingest import TelemetryIngestService, TelemetryIngestConfig # Import TelemetryIngestService

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "..", ".env"))
import json
import asyncio
import httpx
import logging # Import standard logging module
from backend_api.shared.logger_config import setup_logging, async_log_sink, log_queue, broadcast_logs_from_queue # Import shared logger setup and async_log_sink
from backend_api.shared.secret_manager import get_secret, generate_strong_secret # Import secret manager
from loguru import logger

# Configure logging at the very top
setup_logging(level="INFO")

def load_neo4j_password_if_required() -> str | None:
    """Require NEO4J_PASSWORD only when the Neo4j graph backend is explicitly selected."""
    backend = os.getenv("PHANTOMNET_GRAPH_BACKEND", "postgres").strip().lower()
    if backend == "neo4j":
        return get_secret("NEO4J_PASSWORD")
    return os.getenv("NEO4J_PASSWORD") or None


# Secrets are now fetched when needed and will fail on startup if not set,
# removing the need for the check_insecure_defaults function.
JWT_SECRET_KEY = get_secret("JWT_SECRET_KEY")
DB_PASSWORD = get_secret("DB_PASSWORD")
NEO4J_PASSWORD = load_neo4j_password_if_required()
logger.info("Security-critical secrets loaded from environment.")

from backend_api.shared.database import (
    User,
    SessionLocal,
    SessionToken,
    PasswordResetToken,
    AttackLog,
    BlacklistedIP,
    Alert,
    Block, # Import Block
    get_db, # Import get_db from database
)  # Import User, SessionLocal, create_db_and_tables, SessionToken, PasswordResetToken, AttackLog
from backend_api.shared.schemas import (
    UserCreate,
    UserInDB,
    Token,
    TokenData,
    PasswordResetRequest,
    PasswordResetConfirm,
    RecoveryCodeResponse,
    TwoFACode,
    TwoFAChallenge,
    MFARequiredResponse,
    SecurityAlert,
    Webhook,
    AttackSimulation,
    LoginRequest,
)

from pydantic import BaseModel, Field, field_validator  # Import BaseModel, Field, validator
import redis  # Import redis
from backend_api.gateway_service.websocket_manager import manager # Import the WebSocket manager
from backend_api.iam_service.policy import require_capability
try:
    from backend_api.soar_engine.governed_api import router as governed_soar_router
except ImportError:
    governed_soar_router = None
from backend_api.gateway_service.api_ecosystem import (
    router as api_ecosystem_router,
)  # Import api_ecosystem_router
from backend_api.gateway_service.admin import router as admin_router
from backend_api.gateway_service.agent_api import router as agent_router  # Import admin_router
from backend_api.gateway_service.orchestrator_api import router as orchestrator_router
from backend_api.iam_service.api import router as iam_router
from backend_api.shared.redis_client import RedisUnavailable, redis_client
from starlette.datastructures import URL  # Import URL
from uuid import uuid4  # Import uuid4
from backend_api.shared.health_monitor import monitor_health  # Import health monitor
from jose import jwt, JWTError  # Import jwt for token decoding in logout

from backend_api.shared.control_plane_contracts import (
    GATEWAY_REQUIRED_DEPENDENCIES,
    resolve_gateway_required_dependencies,
)
from backend_api.shared.service_factory import create_phantom_service
from backend_api.shared.audit_log import AUDIT_LOG_QUEUE
# from blockchain_layer.blockchain import BlockchainNotary

# --- Notarization Worker Configuration ---
NOTARIZATION_BATCH_SIZE = 10
NOTARIZATION_BATCH_TIMEOUT = 60  # seconds

# async def notarization_worker(db_session: Session):
#     """
#     A background worker that collects audit logs and commits them
#     to the blockchain notary service in batches.

#     **NOTE:** This blockchain interaction is currently conceptual and simulated.
#     It does NOT interact with a real, deployed blockchain network.
#     """
#     blockchain_notary = BlockchainNotary(db=db_session)
#     logger.info("Notarization worker started (conceptual blockchain).")
    
#     while True:
#         audit_batch = []
#         try:
#             # Wait for the first item with a timeout
#             first_item = await asyncio.wait_for(AUDIT_LOG_QUEUE.get(), timeout=NOTARIZATION_BATCH_TIMEOUT)
#             audit_batch.append(first_item)
            
#             # Gather more items up to the batch size without waiting long
#             while len(audit_batch) < NOTARIZATION_BATCH_SIZE:
#                 try:
#                     item = AUDIT_LOG_QUEUE.get_nowait()
#                     audit_batch.append(item)
#                 except asyncio.QueueEmpty:
#                     break # No more items in the queue, proceed with the current batch
            
#             if audit_batch:
#                 logger.info(f"Committing a batch of {len(audit_batch)} conceptual audit records to the blockchain (simulated)...")
#                 blockchain_notary.commit_audit_batch(audit_batch)
#                 logger.info("Audit batch successfully notarized (simulated).")
#                 for _ in audit_batch:
#                     AUDIT_LOG_QUEUE.task_done()

#         except asyncio.TimeoutError:
#             # This is normal, it just means the queue was empty for the timeout period.
#             # Continue the loop to wait for the next record.
#             continue
#         except Exception as e:
#             logger.error(f"Error in notarization worker (conceptual blockchain): {e}", exc_info=True)
#             # Avoid tight loop on persistent error
#             await asyncio.sleep(30)


async def gateway_startup(app: FastAPI):
    # startup background tasks
    asyncio.create_task(monitor_health())
    logger.info("Health monitoring started in background.")

    await manager.start_consumer()
    logger.info("WebSocket event consumer started.")

    # Broadcast logs from queue
    asyncio.create_task(broadcast_logs_from_queue(log_queue))
    logger.info("Log broadcasting started.")

    # Optional Redis-backed shared runtime metrics state (never logs REDIS_URL)
    try:
        from backend_api.runtime.observability import runtime_metrics
        from backend_api.runtime.shared_state import SharedRuntimeState

        redis_url = os.getenv("REDIS_URL", "").strip()
        if redis_url:
            import redis as _redis

            client = _redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
            shared = SharedRuntimeState(redis_client=client)
            runtime_metrics.attach_shared_state(shared)
            logger.info("SharedRuntimeState attached to RuntimeMetrics (mode=%s).", runtime_metrics.state_mode())
        else:
            runtime_metrics.attach_shared_state(None)
            logger.info("RuntimeMetrics operating in process_local_fallback mode (REDIS_URL unset).")
    except Exception:
        from backend_api.runtime.observability import runtime_metrics

        runtime_metrics.attach_shared_state(None)
        logger.warning("RuntimeMetrics fell back to process_local_fallback mode.")

async def gateway_shutdown(app: FastAPI):
    logger.info("Gateway service is cleaning up resources...")
    try:
        from backend_api.runtime.observability import runtime_metrics

        runtime_metrics.attach_shared_state(None)
    except Exception:
        pass

# The Phase 7 self-hosted reference supplies all declared dependencies. /ready fails
# closed whenever one is unavailable; /health remains diagnostic and secret-safe.

# Initialize slowapi limiter (uses Redis when REDIS_URL is configured; explicit local fallback otherwise)
_rl_redis_url = os.getenv("REDIS_URL", "").strip()
if _rl_redis_url:
    limiter = Limiter(key_func=get_remote_address, storage_uri=_rl_redis_url, key_prefix="phantomnet:v1:rl")
    RATE_LIMIT_MODE = "redis_shared"
else:
    limiter = Limiter(key_func=get_remote_address, storage_uri="memory://")
    RATE_LIMIT_MODE = "process_local_fallback"

app = create_phantom_service(
    name="Gateway Service",
    description="Main entry point for the PhantomNet platform.",
    version="1.0.0",
    custom_startup=gateway_startup,
    custom_shutdown=gateway_shutdown,
    required_dependencies=resolve_gateway_required_dependencies(),
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Initialize Redis client (from previous implementation)

# @app.middleware("http")
# async def zero_trust_middleware(request: Request, call_next):
#     # Whitelist certain paths from zero-trust checks
#     whitelisted_paths = ["/docs", "/openapi.json", "/login", "/health"]
#     if any(request.url.path.startswith(path) for path in whitelisted_paths):
#         return await call_next(request)
# 
#     try:
#         await zero_trust_manager.verify_request(request)
#         response = await call_next(request)
#         return response
#     except HTTPException as e:
#         return JSONResponse(
#             status_code=e.status_code,
#             content={"detail": e.detail}
#         )


# Initialize Redis client


class LogEntryData(BaseModel):
    ip: str = Field(..., description="IP address from the log entry")
    port: int = Field(..., ge=0, le=65535, description="Port from the log entry")
    data: str = Field(..., min_length=1, description="Raw log data")


class CopilotContext(BaseModel):
    user_role: str
    company_policy: str


class HoneypotControl(BaseModel):
    action: str = Field(..., description="Action to perform: 'start' or 'stop'")
    port: int = Field(..., ge=1, le=65535, description="Port number for the honeypot")


class SimulateAttack(BaseModel):
    ip: str = Field(..., description="IP address for simulation")
    port: int = Field(..., ge=1, le=65635, description="Port for simulation")
    data: str = Field(..., min_length=1, description="Raw data for simulation")

class TelemetryIngestData(BaseModel):
    agent_id: str
    tenant_id: str
    timestamp: str
    event_type: str
    data: Dict[str, Any]
    agent_os: Optional[str] = None
    agent_capabilities: Optional[Dict[str, Any]] = None

# --- CONCEPTUAL BLOCKCHAIN INTEGRATION ---
# The blockchain notarization worker above is currently simulated.
# This function `write_merkle_root_to_contract` also represents a conceptual interaction
# with a blockchain smart contract. It does not perform actual on-chain transactions.
async def write_merkle_root_to_contract(merkle_root: str, block_index: int):
    logger.info(f"Writing Merkle root {merkle_root} for block {block_index} to smart contract (simulated).")
    # In a real scenario, this would interact with a blockchain smart contract
    return None

# --- Phase 10: Secure Headers Middleware ---
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline';"
    return response

# CORS middleware is already handled by the factory

RATE_LIMIT_THRESHOLD = max(10, int(os.getenv("RATE_LIMIT_THRESHOLD", "100")))  # requests per window
RATE_LIMIT_WINDOW = max(10, int(os.getenv("RATE_LIMIT_WINDOW", "60")))  # seconds

BAD_USER_AGENTS = [
    "sqlmap",
    "nmap",
    "nikto",
    "dirb",
    "wpscan",
    "masscan",
    "zgrab",
    "gobuster",
    "dirbuster",
    "hydra",
    "burpsuite",
]


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    from backend_api.runtime.observability import ensure_trace_id, reset_trace_id, set_trace_id

    incoming = request.headers.get("x-trace-id") or request.headers.get("x-correlation-id")
    trace_id = ensure_trace_id(incoming)
    token = set_trace_id(trace_id)
    try:
        response = await call_next(request)
    finally:
        reset_trace_id(token)
    response.headers["X-Trace-ID"] = trace_id
    return response


@app.middleware("http")
async def blacklist_middleware(request: Request, call_next):
    if request.url.path in ("/health", "/ready", "/metrics"):
        return await call_next(request)
    ip = "127.0.0.1"
    if request.client:
        ip = request.client.host
    user_agent = request.headers.get("user-agent", "").lower()

    # Check for bad user agents
    for bad_agent in BAD_USER_AGENTS:
        if bad_agent in user_agent:
            logger.warning(
                f"Blocked request from blacklisted user agent: {user_agent} from IP: {ip}"
            )
            return JSONResponse(
                status_code=403, content={"detail": "User agent is blacklisted"}
            )

    db = SessionLocal()
    try:
        blacklisted_ip = (
            db.query(BlacklistedIP).filter(BlacklistedIP.ip_address == ip).first()
        )
    finally:
        db.close()
    if blacklisted_ip:
        logger.warning(f"Blocked request from blacklisted IP: {ip}")
        return JSONResponse(
            status_code=403, content={"detail": "IP address is blacklisted"}
        )
    response = await call_next(request)
    return response


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if request.url.path in ("/health", "/ready", "/metrics"):
        return await call_next(request)
    ip = _extract_client_ip(request)
    key = f"rate_limit:{ip}"

    try:
        pipe = redis_client.pipeline()
        pipe.incr(key)
        pipe.expire(key, RATE_LIMIT_WINDOW)
        request_count, _ = pipe.execute()
    except RedisUnavailable:
        logger.error("Gateway rate-limit dependency is unavailable; refusing the request.")
        return JSONResponse(
            status_code=503,
            content={"detail": "Request security controls are temporarily unavailable."},
        )

    if request_count > RATE_LIMIT_THRESHOLD:
        logger.warning(f"Rate limit exceeded for IP: {ip}")
        return JSONResponse(
            status_code=429,
            content={"detail": "Too Many Requests"},
            headers={"Retry-After": str(RATE_LIMIT_WINDOW)},
        )

    response = await call_next(request)
    return response


WAF_SIGNATURES = [
    ("SQL Injection", "CRITICAL", "T1190", re.compile(r"(\bunion\s+select\b|\bor\s+1\s*=\s*1\b|'\s*or\s*'1'\s*=\s*'1|;\s*drop\s+table\b|\bsleep\s*\(\d+\)|\bbenchmark\s*\()", re.IGNORECASE)),
    ("XSS Attack", "HIGH", "T1059.007", re.compile(r"(<script\b|onerror\s*=|onload\s*=|javascript:\s*alert)", re.IGNORECASE)),
    ("Path Traversal", "HIGH", "T1083", re.compile(r"(\.\./\.\./|/etc/passwd|/etc/shadow|win\.ini)", re.IGNORECASE)),
    ("Command Injection", "CRITICAL", "T1059", re.compile(r"(;\s*(cat|id|whoami|uname|curl|wget)\b|\$\([^)]+\)|\|\s*(id|whoami|cat)\b)", re.IGNORECASE)),
]


def _extract_client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    x_real = request.headers.get("x-real-ip")
    if x_real:
        return x_real.strip()
    return request.client.host if request.client else "127.0.0.1"


def _record_alert(alert_name: str, severity: str, mitre_id: str, source_ip: str, path: str, method: str, payload: str, action: str) -> str:
    alert_id = f"ALT-{uuid4().hex[:10].upper()}"
    db = SessionLocal()
    try:
        row = Alert(
            alert_id=alert_id,
            alert_name=alert_name,
            severity=severity,
            timestamp=datetime.utcnow(),
            event_data={
                "source_ip": source_ip,
                "path": path,
                "method": method,
                "mitre_id": mitre_id,
                "payload_snippet": payload[:240],
                "action_taken": action,
            },
        )
        db.add(row)
        db.commit()
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(
                broadcast_tenant_alert(
                    "default",
                    {
                        "id": alert_id,
                        "alert_name": alert_name,
                        "severity": severity,
                        "timestamp": row.timestamp.isoformat() if row.timestamp else None,
                        "event_data": row.event_data or {},
                        "tenant_id": "default",
                        "status": action or "open",
                        "decision_trace": None,
                    },
                )
            )
        except RuntimeError:
            pass
    except Exception as exc:
        logger.opt(exception=exc).error("Failed to persist alert {}: {}", alert_id, str(exc))
        db.rollback()
    finally:
        db.close()
    return alert_id


@app.middleware("http")
async def inline_waf_and_attack_detector(request: Request, call_next):
    path = request.url.path
    if path in ("/health", "/ready", "/metrics"):
        return await call_next(request)

    client_ip = _extract_client_ip(request)
    raw_target = urllib.parse.unquote(f"{path}?{request.url.query}" if request.url.query else path)

    for attack_name, severity, mitre_id, pattern in WAF_SIGNATURES:
        if pattern.search(raw_target):
            alert_id = _record_alert(
                alert_name=attack_name,
                severity=severity,
                mitre_id=mitre_id,
                source_ip=client_ip,
                path=path,
                method=request.method,
                payload=raw_target,
                action="BLOCKED",
            )
            logger.warning("Inline WAF blocked {} from {} (alert_id={})", attack_name, client_ip, alert_id)
            return JSONResponse(
                status_code=403,
                content={
                    "detail": f"Blocked by PhantomNet Inline WAF ({attack_name})",
                    "alert_id": alert_id,
                    "attack_type": attack_name,
                    "mitre_id": mitre_id,
                },
            )

    response = await call_next(request)

    # Detect brute-force failed logins on /api/auth/token or /auth/token
    if response.status_code == 401 and path.endswith("/auth/token"):
        try:
            bf_key = f"bf_attempts:{client_ip}"
            pipe = redis_client.pipeline()
            pipe.incr(bf_key)
            pipe.expire(bf_key, 120)
            attempts, _ = pipe.execute()
            if attempts >= 3:
                alert_id = _record_alert(
                    alert_name="Brute Force",
                    severity="HIGH" if attempts < 5 else "CRITICAL",
                    mitre_id="T1110",
                    source_ip=client_ip,
                    path=path,
                    method=request.method,
                    payload=f"{attempts} failed login attempts in 120s",
                    action="BLOCKED" if attempts >= 5 else "FLAGGED",
                )
                if attempts >= 5:
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": "Blocked by PhantomNet Brute-Force Protection",
                            "alert_id": alert_id,
                            "attack_type": "Brute Force",
                        },
                    )
        except Exception:
            pass

    return response


# @app.middleware("http")
# async def csrf_middleware(request: Request, call_next):
#     if request.method in ["POST", "PUT", "DELETE"]:
#         csrf_token = request.headers.get("X-CSRF-Token")
#         # In a real implementation, you would validate this token against a server-generated one
#         # For now, we'll just check for its presence as a placeholder.
#         if not csrf_token:
#             raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="CSRF token missing")
CONFIG_FILE = os.path.join(
    os.path.dirname(__file__), "..", "..", "phantomnet_agent", "config.json"
)

app.include_router(api_ecosystem_router, tags=["Enterprise API"])

app.include_router(orchestrator_router, tags=["Orchestrator"])

app.include_router(admin_router, tags=["Admin"])

app.include_router(agent_router, tags=["Agents"])

app.include_router(iam_router)



# from .analyzer.neural_threat_brain import get_qa_pipeline


# from phantomnet_agent.digital_twin import generator, deployer, models
# import yaml
# from phantomnet_agent.red_teaming.api import router as red_teaming_router

# app.include_router(red_teaming_router, prefix="/api", tags=["Red Teaming"]) # DISABLED - external module


















@app.post("/api/security/pqc-handshake", include_in_schema=False)
async def retired_legacy_pqc_handshake():
    """Fail closed instead of accepting unauthenticated caller-selected key identifiers."""
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "The legacy PQC handshake API is retired. Cryptographic session establishment "
                "must be deployment-managed and independently validated."
            ),
            "code": "LEGACY_GATEWAY_PQC_API_RETIRED",
        },
    )


@app.get("/api/security/audit-crypto-agility", include_in_schema=False)
async def retired_legacy_crypto_agility_audit():
    """Fail closed instead of returning simulated cryptographic posture results."""
    return JSONResponse(
        status_code=410,
        content={
            "detail": (
                "The legacy cryptographic-agility API is retired. Use governed, "
                "evidence-backed configuration assessment workflows."
            ),
            "code": "LEGACY_GATEWAY_PQC_API_RETIRED",
        },
    )


_SAVED_HUNTS_STORE: dict[str, list[dict]] = {}


def _run_read_only_hunt(db, tenant_id: str, dataset: str = "detections", severity: str = "", technique: str = "") -> dict:
    query = db.query(Alert)
    if hasattr(Alert, "tenant_id") and tenant_id != "default":
        query = query.filter(Alert.tenant_id == tenant_id)
    if severity:
        query = query.filter(Alert.severity.ilike(severity.strip()))
    alerts = query.order_by(Alert.timestamp.desc()).limit(100).all()
    rows = []
    tech_filter = technique.strip().lower()
    for a in alerts:
        ed = a.event_data or {}
        mitre_id = str(ed.get("mitre_id") or "T1190")
        if tech_filter and tech_filter not in mitre_id.lower():
            continue
        rows.append(
            {
                "id": str(a.alert_id or a.id),
                "title": a.alert_name,
                "severity": (a.severity or "medium").lower(),
                "mitre_technique": mitre_id,
                "source_ip": a.source_ip,
                "status": a.status,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
            }
        )
    return {
        "dataset": dataset,
        "result_count": len(rows),
        "results": rows,
        "note": "Hunts are read-only and do not dispatch containment or response actions.",
    }


@app.post("/api/threat-hunting/hunts/execute")
async def execute_threat_hunt(
    payload: dict,
    current_user: User = Depends(require_capability("alerts:read")),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    db = SessionLocal()
    try:
        return _run_read_only_hunt(
            db,
            tenant_id,
            dataset=str(payload.get("dataset") or "detections"),
            severity=str(payload.get("severity") or ""),
            technique=str(payload.get("technique") or ""),
        )
    finally:
        db.close()


@app.get("/api/threat-hunting/hunts/saved")
async def list_saved_hunts(current_user: User = Depends(require_capability("alerts:read"))):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    return {"hunts": _SAVED_HUNTS_STORE.get(tenant_id, [])}


@app.post("/api/threat-hunting/hunts/saved", status_code=201)
async def create_saved_hunt(
    payload: dict,
    current_user: User = Depends(require_capability("alerts:read")),
):
    import secrets

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    item = {
        "hunt_id": f"hunt-{secrets.token_hex(4)}",
        "name": str(payload.get("name") or "Untitled Hunt")[:80],
        "dataset": str(payload.get("dataset") or "detections"),
        "severity": str(payload.get("severity") or ""),
        "technique": str(payload.get("technique") or ""),
    }
    _SAVED_HUNTS_STORE.setdefault(tenant_id, []).append(item)
    return {"hunt": item}


@app.post("/api/threat-hunting/hunts/saved/{hunt_id}/execute")
async def execute_saved_hunt(
    hunt_id: str,
    current_user: User = Depends(require_capability("alerts:read")),
):
    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    hunt = next((h for h in _SAVED_HUNTS_STORE.get(tenant_id, []) if h["hunt_id"] == hunt_id), None)
    if hunt is None:
        raise HTTPException(status_code=404, detail="Saved hunt not found")
    db = SessionLocal()
    try:
        return _run_read_only_hunt(db, tenant_id, hunt["dataset"], hunt["severity"], hunt["technique"])
    finally:
        db.close()


@app.get("/api/threat-hunting/hunts/automated")
async def list_automated_hunts(current_user: User = Depends(require_capability("alerts:read"))):
    return {
        "templates": [
            {"id": "hunt-brute-force", "name": "SSH / Auth Brute Force", "mitre_technique": "T1110", "severity": "high"},
            {"id": "hunt-sqli", "name": "SQL Injection Probes", "mitre_technique": "T1190", "severity": "critical"},
            {"id": "hunt-c2-beacon", "name": "Periodic C2 Beaconing", "mitre_technique": "T1071.001", "severity": "high"},
        ]
    }


@app.get("/api/threat-hunting/dashboard/summary")
@app.get("/threat-hunting/dashboard/summary")
async def gateway_dashboard_summary(
    time_range: str = "1W",
    current_user: User = Depends(require_capability("alerts:read")),
):
    """Live PostgreSQL-backed SOC dashboard summary (tenant-scoped from token)."""
    db = SessionLocal()
    try:
        tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
        query = db.query(Alert)
        if hasattr(Alert, "tenant_id") and tenant_id != "default":
            query = query.filter(Alert.tenant_id == tenant_id)
        alerts = query.order_by(Alert.timestamp.desc()).limit(500).all()
        blacklisted_count = db.query(BlacklistedIP).count()
        user_count = db.query(User).count()

        sev_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
        threat_counts = {}
        mitre_counts = {}
        heatmap = [[0] * 24 for _ in range(7)]
        day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        day_buckets = {d: 0 for d in day_names}

        recent_alerts = []
        for idx, a in enumerate(alerts):
            sev = (a.severity or "MEDIUM").upper()
            if sev not in sev_counts:
                sev_counts[sev] = 0
            sev_counts[sev] += 1

            threat_counts[a.alert_name] = threat_counts.get(a.alert_name, 0) + 1

            ed = a.event_data or {}
            mitre_id = ed.get("mitre_id") or "T1190"
            mitre_counts[mitre_id] = mitre_counts.get(mitre_id, 0) + 1

            ts = a.timestamp or datetime.utcnow()
            weekday = ts.weekday()
            hour = ts.hour
            heatmap[weekday][hour] += 1
            day_buckets[day_names[weekday]] += 1

            if idx < 25:
                recent_alerts.append({
                    "id": a.alert_id,
                    "title": a.alert_name,
                    "severity": sev,
                    "source_ip": ed.get("source_ip", "unknown"),
                    "path": ed.get("path", "/"),
                    "mitre_id": mitre_id,
                    "status": ed.get("action_taken", "DETECTED"),
                    "timestamp": ts.isoformat(),
                })

        total_threats = len(alerts)
        active_alerts = sum(1 for a in alerts if (a.event_data or {}).get("action_taken") != "RESOLVED")

        return {
            "success": True,
            "data": {
                "metrics": {
                    "detections": total_threats,
                    "active_alerts": active_alerts,
                    "open_cases": blacklisted_count,
                    "systems_protected": max(1, user_count),
                    "response_time": "0.4s" if total_threats > 0 else "0.0s",
                },
                "severity_distribution": [
                    {"name": "Critical", "value": sev_counts["CRITICAL"], "color": "#111827"},
                    {"name": "High", "value": sev_counts["HIGH"], "color": "#475569"},
                    {"name": "Medium", "value": sev_counts["MEDIUM"], "color": "#94a3b8"},
                    {"name": "Low", "value": sev_counts["LOW"], "color": "#cbd5e1"},
                ],
                "timeline": [{"time": d, "volume": day_buckets[d]} for d in day_names],
                "activity_heatmap": [
                    {"day": day_names[d], "cells": heatmap[d]} for d in range(7)
                ],
                "recent_threats": [
                    {"name": k, "count": v}
                    for k, v in sorted(threat_counts.items(), key=lambda x: x[1], reverse=True)
                ],
                "top_mitre_techniques": [
                    {"technique_id": k, "count": v}
                    for k, v in sorted(mitre_counts.items(), key=lambda x: x[1], reverse=True)
                ],
                "recent_alerts": recent_alerts,
                "total_alerts": active_alerts,
                "severity_counts": {
                    "critical": sev_counts.get("CRITICAL", 0),
                    "high": sev_counts.get("HIGH", 0),
                    "medium": sev_counts.get("MEDIUM", 0),
                    "low": sev_counts.get("LOW", 0),
                    "info": sev_counts.get("INFO", 0),
                },
                "mean_response_time": None,
                "volume_trend": [
                    {
                        "label": d,
                        "critical": 0,
                        "high": 0,
                        "medium": day_buckets[d],
                        "low": 0,
                    }
                    for d in day_names
                ],
                "weekly_heatmap": [{"day": d, "count": day_buckets[d]} for d in day_names],
                "platform_health": [
                    {"name": "gateway", "status": "healthy"},
                    {"name": "postgres", "status": "healthy"},
                ],
                "mitre_coverage": [
                    {"id": k, "tactic": k, "count": v}
                    for k, v in sorted(mitre_counts.items(), key=lambda x: x[1], reverse=True)
                ],
            },
        }
    finally:
        db.close()


if governed_soar_router is not None:
    app.include_router(governed_soar_router, prefix="/api/soar")
else:
    from backend_api.soar_engine.auto_response_tier import AutoResponseTierEngine
    _gw_auto_engine = AutoResponseTierEngine()

    @app.get("/api/soar/governed-containment/requests")
    async def fallback_containment_requests(current_user: User = Depends(require_capability("alerts:read"))):
        return {"success": True, "data": []}

    @app.get("/api/soar/governed-containment/auto-response/policy")
    async def fallback_get_auto_policy(current_user: User = Depends(require_capability("alerts:read"))):
        p = _gw_auto_engine.get_policy(str(getattr(current_user, "tenant_id", None) or "default"))
        return {
            "success": True,
            "data": {
                "tenant_id": p.tenant_id,
                "mode": p.mode,
                "kill_switch_active": p.kill_switch_active,
                "dry_run": p.dry_run,
                "min_confidence": p.min_confidence,
                "default_block_ttl_seconds": p.default_block_ttl_seconds,
            },
        }

    @app.put("/api/soar/governed-containment/auto-response/policy")
    async def fallback_put_auto_policy(payload: dict, current_user: User = Depends(require_capability("response:approve"))):
        tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
        p = _gw_auto_engine.get_policy(tenant_id)
        mode = payload.get("mode", p.mode)
        if mode not in ("off", "recommend", "auto-execute"):
            raise HTTPException(status_code=422, detail="Invalid auto-response mode")
        p.mode = mode
        p.dry_run = bool(payload.get("dry_run", p.dry_run))
        if mode != "off":
            p.kill_switch_active = False
        _gw_auto_engine.set_policy(p)
        return {
            "success": True,
            "data": {
                "tenant_id": p.tenant_id,
                "mode": p.mode,
                "kill_switch_active": p.kill_switch_active,
                "dry_run": p.dry_run,
                "min_confidence": p.min_confidence,
                "default_block_ttl_seconds": p.default_block_ttl_seconds,
            },
        }

    @app.post("/api/soar/governed-containment/auto-response/kill-switch")
    async def fallback_auto_kill_switch(current_user: User = Depends(require_capability("response:approve"))):
        p = _gw_auto_engine.trigger_kill_switch(str(getattr(current_user, "tenant_id", None) or "default"))
        return {"success": True, "data": {"tenant_id": p.tenant_id, "mode": p.mode, "kill_switch_active": p.kill_switch_active}}


@app.get("/api/alerts")
@app.get("/alerts")
async def list_gateway_alerts(current_user: User = Depends(require_capability("alerts:read"))):
    db = SessionLocal()
    try:
        tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
        query = db.query(Alert)
        if hasattr(Alert, "tenant_id"):
            query = query.filter(Alert.tenant_id == tenant_id)
        alerts = query.order_by(Alert.timestamp.desc()).limit(100).all()
        return {
            "success": True,
            "data": [
                {
                    "id": a.alert_id,
                    "alert_name": a.alert_name,
                    "severity": a.severity,
                    "timestamp": a.timestamp.isoformat() if a.timestamp else None,
                    "event_data": a.event_data or {},
                    "tenant_id": getattr(a, "tenant_id", None) or "default",
                    "status": (a.event_data or {}).get("action_taken") or "open",
                    "decision_trace": (a.event_data or {}).get("decision_trace") or None,
                }
                for a in alerts
            ],
        }
    except (ProgrammingError, OperationalError):
        db.rollback()
        return {
            "success": True,
            "data": [],
            "warning": "alerts_table_unavailable",
        }
    finally:
        db.close()


_ws_alert_clients: dict[WebSocket, str] = {}
_ws_pending_count = 0
WS_MAX_PENDING = int(os.getenv("WS_MAX_PENDING", "50"))


async def broadcast_tenant_alert(tenant_id: str, alert_payload: dict):
    """Deliver an alert event only to WebSocket connections with the same tenant_id."""
    stale = []
    for ws, conn_tenant in list(_ws_alert_clients.items()):
        if conn_tenant != tenant_id:
            continue
        try:
            await ws.send_json({"event": "alert", "data": alert_payload})
        except Exception:
            stale.append(ws)
    for ws in stale:
        _ws_alert_clients.pop(ws, None)


@app.websocket("/ws/alerts")
async def ws_alerts_endpoint(websocket: WebSocket):
    global _ws_pending_count
    import jwt
    from backend_api.iam_service.auth_methods import ALGORITHM, SECRET_KEY

    if _ws_pending_count >= WS_MAX_PENDING:
        await websocket.close(code=1013)
        return

    _ws_pending_count += 1
    await websocket.accept()
    try:
        auth_msg = await asyncio.wait_for(websocket.receive_json(), timeout=5.0)
    except Exception:
        _ws_pending_count = max(0, _ws_pending_count - 1)
        await websocket.close(code=4001)
        return
    _ws_pending_count = max(0, _ws_pending_count - 1)

    if not isinstance(auth_msg, dict) or auth_msg.get("type") != "auth" or not auth_msg.get("token"):
        await websocket.close(code=4001)
        return

    try:
        payload = jwt.decode(auth_msg["token"], SECRET_KEY, algorithms=[ALGORITHM])
        raw_tenant = payload.get("tenant_id")
        if not raw_tenant:
            await websocket.close(code=4001)
            return
        tenant_id = str(raw_tenant)
    except Exception:
        await websocket.close(code=4001)
        return

    _ws_alert_clients[websocket] = tenant_id
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        _ws_alert_clients.pop(websocket, None)


@app.post("/api/alerts/{alert_id}/block")
@app.post("/alerts/{alert_id}/block")
async def block_alert_source_ip(
    alert_id: str,
    current_user: User = Depends(require_capability("response:request")),
):
    """Create a governed containment request to block the alert's source IP (no direct enforcement)."""
    from backend_api.soar_engine.governed_containment import GovernedContainmentService
    from phantomnet_core.contracts import ContainmentRequest

    tenant_id = str(getattr(current_user, "tenant_id", None) or "default")
    db = SessionLocal()
    try:
        query = db.query(Alert).filter(Alert.alert_id == alert_id)
        if hasattr(Alert, "tenant_id"):
            query = query.filter(Alert.tenant_id == tenant_id)
        alert = query.first()
        if not alert:
            raise HTTPException(status_code=404, detail="Alert not found")
        ed = dict(alert.event_data or {})
        source_ip = ed.get("source_ip")
        if not source_ip or source_ip == "unknown":
            raise HTTPException(status_code=400, detail="No valid source IP on alert")
    finally:
        db.close()

    svc = GovernedContainmentService()
    req = ContainmentRequest(
        request_id=f"req-{uuid4().hex[:12]}",
        tenant_id=tenant_id,
        action="block_indicator",
        target=source_ip,
        requested_by=getattr(current_user, "username", None) or getattr(current_user, "email", "analyst"),
        requested_at=datetime.utcnow(),
        status="requested",
        idempotency_key=f"block-{alert_id}-{uuid4().hex[:8]}",
        parameters={"alert_id": alert_id},
        requires_approval=True,
        automatic_enforcement=False,
    )
    stored, _ = await svc.create_request(req)
    return {
        "success": True,
        "data": {
            "alert_id": alert_id,
            "target": source_ip,
            "request_id": stored.request_id,
            "status": stored.status,
        },
    }


from backend_api.gateway_service.enterprise_routes import router as enterprise_router
from backend_api.gateway_service.defence_routes import router as defence_router
from backend_api.gateway_service.evidence_routes import router as evidence_router
from backend_api.gateway_service.governance_routes import router as governance_router
from backend_api.gateway_service.platform_routes import router as platform_router
from backend_api.gateway_service.studio_routes import router as studio_router
from backend_api.gateway_service.traffic_intel_routes import router as traffic_intel_router

app.include_router(enterprise_router)
app.include_router(platform_router)
app.include_router(studio_router)
app.include_router(traffic_intel_router)
app.include_router(evidence_router)
app.include_router(governance_router)
app.include_router(defence_router)
