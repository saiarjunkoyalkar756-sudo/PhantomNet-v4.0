# backend_api/shared/database.py
import os
import datetime
import uuid
import sys
from typing import Dict, Any, AsyncGenerator

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base, relationship
from sqlalchemy import (
    BigInteger,
    Column,
    Integer,
    String,
    DateTime,
    Boolean,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    event,
    inspect,
    text
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as pgUUID
from sqlalchemy.types import TypeDecorator, CHAR
from sqlalchemy.ext.compiler import compiles

@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(element, compiler, **kw):
    return "JSON"

class UUID(TypeDecorator):
    """Platform-independent UUID type.
    Uses PostgreSQL's UUID type, otherwise CHAR(36).
    """
    impl = CHAR
    cache_ok = True

    def __init__(self, as_uuid=True, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.as_uuid = as_uuid

    def load_dialect_impl(self, dialect):
        if dialect.name == 'postgresql':
            return dialect.type_descriptor(pgUUID(as_uuid=self.as_uuid))
        else:
            return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return value
        try:
            # Try parsing as standard string format first
            return uuid.UUID(str(value))
        except ValueError:
            # Fall back to parsing as integer in case SQLite stored it as integer
            return uuid.UUID(int=int(value))


class UUIDString(TypeDecorator):
    """Stores UUIDs as VARCHAR(36) on all dialects (matching legacy tenants.id schema)
    while preserving Python uuid.UUID objects on read and accepting UUID/str on write.
    """

    impl = String(36)
    cache_ok = True

    def __init__(self, as_uuid=True, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.as_uuid = as_uuid

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if isinstance(value, uuid.UUID):
            return str(value)
        return str(uuid.UUID(str(value)))

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if not self.as_uuid:
            return str(value)
        if isinstance(value, uuid.UUID):
            return value
        return uuid.UUID(str(value))

from backend_api.shared.settings import settings
DATABASE_URL = settings.DATABASE_URL

# Async engine with connection pooling
if "sqlite" in DATABASE_URL:
    engine = create_async_engine(
        DATABASE_URL,
        echo=False
    )
else:
    engine = create_async_engine(
        DATABASE_URL,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        echo=False
    )

# Async session factory
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False
)

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Create a synchronous engine and session factory (SessionLocal) for synchronous/legacy operations
sync_db_url = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://").replace("sqlite+aiosqlite://", "sqlite://")
if "sqlite" in sync_db_url:
    sync_engine = create_engine(
        sync_db_url
    )
else:
    sync_engine = create_engine(
        sync_db_url,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True
    )
SessionLocal = sessionmaker(
    bind=sync_engine,
    autocommit=False,
    autoflush=False
)

Base = declarative_base()

# --- Models ---

class Tenant(Base):
    __tablename__ = "tenants"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, unique=True, nullable=False)
    name = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    is_active = Column(Boolean, default=True)

DEFAULT_TENANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, default=DEFAULT_TENANT_ID)
    username = Column(String, unique=True, index=True)
    hashed_password = Column(String)
    role = Column(String)
    twofa_enforced = Column(Boolean, default=False)
    totp_secret = Column(String, nullable=True)
    webauthn_enabled = Column(Boolean, default=False)
    trust_score = Column(Float, default=100.0)
    bio_baseline = Column(JSONB, nullable=True)

class SessionToken(Base):
    __tablename__ = "session_tokens"
    id = Column(Integer, primary_key=True, index=True)
    jti = Column(String, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.datetime.now(datetime.timezone.utc))
    expires_at = Column(DateTime(timezone=True))
    is_valid = Column(Boolean, default=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)
    ip = Column(String)
    user_agent = Column(String)
    device_fingerprint = Column(String, nullable=True)
    anomaly_score = Column(Float, nullable=True)
    city = Column(String, nullable=True)
    region = Column(String, nullable=True)
    country = Column(String, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)

class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id = Column(Integer, primary_key=True, index=True)
    token_id = Column(String, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    issued_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    expires_at = Column(DateTime)
    used_at = Column(DateTime, nullable=True)
    ip_request = Column(String)
    ip_use = Column(String, nullable=True)

class AttackLog(Base):
    __tablename__ = "attack_logs"
    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    ip = Column(String)
    port = Column(Integer)
    data = Column(String)
    attack_type = Column(String)
    confidence_score = Column(Float)
    is_anomaly = Column(Boolean, default=False)
    anomaly_score = Column(Float)
    is_verified_threat = Column(Boolean, default=False)
    is_blacklisted = Column(Boolean, default=False)

class BlacklistedIP(Base):
    __tablename__ = "blacklisted_ips"
    id = Column(Integer, primary_key=True, index=True)
    ip_address = Column(String, unique=True, index=True)
    reason = Column(String)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))

class RecoveryCode(Base):
    __tablename__ = "recovery_codes"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    code_hash = Column(String, nullable=False)
    used_at = Column(DateTime, nullable=True)

class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(String, unique=True, nullable=False)
    alert_name = Column(String, nullable=False)
    severity = Column(String, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    event_data = Column(JSONB)

class NormalizedEvent(Base):
    __tablename__ = "normalized_events"
    id = Column(Integer, primary_key=True, index=True)
    event_id = Column(String, unique=True, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    source = Column(String, nullable=False)
    event_type = Column(String, nullable=False)
    details = Column(JSONB)

class DetectionRecordRow(Base):
    """Durable canonical detection evidence created from normalized event delivery."""
    __tablename__ = "detection_records"
    __table_args__ = (
        UniqueConstraint("tenant_id", "event_id", "rule_id", name="uq_detection_record_event_rule"),
    )

    id = Column(Integer, primary_key=True, index=True)
    detection_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    event_id = Column(String, nullable=False, index=True)
    rule_id = Column(String, nullable=False, index=True)
    rule_version = Column(String, nullable=False)
    correlation_id = Column(String, nullable=True, index=True)
    severity = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    status = Column(String, nullable=False, default="detected")
    detected_at = Column(DateTime(timezone=True), nullable=False, index=True)
    evidence = Column(JSONB, nullable=False)
    mitre_evidence = Column(JSONB, nullable=False)
    tags = Column(JSONB, nullable=False)
    automatic_enforcement = Column(Boolean, nullable=False, default=False)


class AnalystAlertRow(Base):
    """Durable analyst workflow derived from one or more canonical detections."""
    __tablename__ = "analyst_alerts"

    id = Column(Integer, primary_key=True, index=True)
    alert_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    detection_ids = Column(JSONB, nullable=False)
    correlation_id = Column(String, nullable=True, index=True)
    title = Column(String, nullable=False)
    severity = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default="new", index=True)
    first_seen = Column(DateTime(timezone=True), nullable=False, index=True)
    last_seen = Column(DateTime(timezone=True), nullable=False, index=True)
    occurrence_count = Column(Integer, nullable=False, default=1)
    suppression_key = Column(String, nullable=False, index=True)
    suppressed_by_alert_id = Column(String, nullable=True)
    mitre_evidence = Column(JSONB, nullable=False)
    evidence = Column(JSONB, nullable=False)
    case_id = Column(String, nullable=True, index=True)
    triaged_by = Column(String, nullable=True)


class InvestigationCaseRow(Base):
    """Durable analyst investigation lifecycle linked to tenant-owned alerts."""
    __tablename__ = "investigation_cases"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    alert_ids = Column(JSONB, nullable=False)
    title = Column(String, nullable=False)
    severity = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default="new", index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, index=True)
    created_by = Column(String, nullable=False)
    assigned_to = Column(String, nullable=True)
    evidence = Column(JSONB, nullable=False)
    timeline = Column(JSONB, nullable=False)


class CasePlaybookRunRow(Base):
    """Durable non-executing playbook lifecycle evidence for one investigation case."""
    __tablename__ = "case_playbook_runs"

    id = Column(Integer, primary_key=True, index=True)
    run_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    case_id = Column(String, ForeignKey("investigation_cases.case_id"), nullable=False, index=True)
    playbook_id = Column(String, nullable=False)
    playbook_version = Column(String, nullable=False)
    status = Column(String, nullable=False, default="requested", index=True)
    requires_approval = Column(Boolean, nullable=False, default=True)
    requested_by = Column(String, nullable=False)
    approved_by = Column(String, nullable=True)
    requested_at = Column(DateTime(timezone=True), nullable=False, index=True)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    evidence = Column(JSONB, nullable=False)


class SavedHuntRow(Base):
    """A tenant-owned, structured hunt definition with no executable query text."""
    __tablename__ = "saved_hunts"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_saved_hunt_tenant_name"),)

    id = Column(Integer, primary_key=True, index=True)
    hunt_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    dataset = Column(String, nullable=False)
    filters = Column(JSONB, nullable=False)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, index=True)


class EndpointAssetRow(Base):
    """Current endpoint inventory state reported by a trusted agent or read-only integration."""
    __tablename__ = "endpoint_assets"
    __table_args__ = (UniqueConstraint("tenant_id", "agent_id", name="uq_endpoint_asset_tenant_agent"),)

    id = Column(Integer, primary_key=True, index=True)
    asset_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=False, index=True)
    platform = Column(String, nullable=False)
    os_version = Column(String, nullable=True)
    ip_addresses = Column(JSONB, nullable=False)
    software = Column(JSONB, nullable=False)
    tags = Column(JSONB, nullable=False)
    source = Column(String, nullable=False)
    last_seen = Column(DateTime(timezone=True), nullable=False, index=True)
    evidence = Column(JSONB, nullable=False)


class HostIntegrityObservationRow(Base):
    """Append-only endpoint integrity evidence; ingestion does not execute host actions."""
    __tablename__ = "host_integrity_observations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "source", "source_event_id", name="uq_integrity_source_event"),
    )

    id = Column(Integer, primary_key=True, index=True)
    observation_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    asset_id = Column(String, ForeignKey("endpoint_assets.asset_id"), nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    source_event_id = Column(String, nullable=False)
    source = Column(String, nullable=False)
    check_type = Column(String, nullable=False)
    status = Column(String, nullable=False, index=True)
    severity = Column(String, nullable=False, index=True)
    observed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    path = Column(String, nullable=True)
    observed_hash = Column(String, nullable=True)
    expected_hash = Column(String, nullable=True)
    evidence = Column(JSONB, nullable=False)
    automatic_enforcement = Column(Boolean, nullable=False, default=False)


class IntegratedEvidenceRow(Base):
    """Durable tenant-owned read-only evidence with explicit adapter provenance."""

    __tablename__ = "integrated_evidence"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id",
            "source_kind",
            "source_name",
            "source_record_id",
            "payload_fingerprint",
            name="uq_integrated_evidence_source_fingerprint",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    evidence_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    source_kind = Column(String, nullable=False, index=True)
    source_name = Column(String, nullable=False, index=True)
    source_record_id = Column(String, nullable=False, index=True)
    observed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    collected_at = Column(DateTime(timezone=True), nullable=False, index=True)
    payload = Column(JSONB, nullable=False)
    tags = Column(JSONB, nullable=False)
    provenance = Column(JSONB, nullable=False)
    payload_fingerprint = Column(String(64), nullable=False, index=True)
    read_only = Column(Boolean, nullable=False, default=True)
    automatic_enforcement = Column(Boolean, nullable=False, default=False)


class WazuhForwarderRow(Base):
    """Tenant-bound read-only forwarder registration; only a token digest is stored."""
    __tablename__ = "wazuh_forwarders"
    __table_args__ = (UniqueConstraint("tenant_id", "name", name="uq_wazuh_forwarder_tenant_name"),)

    id = Column(Integer, primary_key=True, index=True)
    forwarder_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    token_digest = Column(String, nullable=False)
    token_prefix = Column(String, nullable=False)
    status = Column(String, nullable=False, default="active", index=True)
    created_by = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    last_seen_at = Column(DateTime(timezone=True), nullable=True)
    last_sequence = Column(Integer, nullable=False, default=0)


class WazuhForwarderBatchRow(Base):
    """Replay-protection receipt for one ordered telemetry batch."""
    __tablename__ = "wazuh_forwarder_batches"
    __table_args__ = (
        UniqueConstraint("forwarder_id", "sequence", name="uq_wazuh_forwarder_sequence"),
        UniqueConstraint("forwarder_id", "batch_id", name="uq_wazuh_forwarder_batch"),
    )

    id = Column(Integer, primary_key=True, index=True)
    forwarder_id = Column(String, ForeignKey("wazuh_forwarders.forwarder_id"), nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    batch_id = Column(String, nullable=False)
    sequence = Column(Integer, nullable=False)
    received_at = Column(DateTime(timezone=True), nullable=False, index=True)
    alert_count = Column(Integer, nullable=False)


class WazuhResponseReceiptRow(Base):
    """Signed endpoint receipt used to prove a named Wazuh Active Response outcome."""
    __tablename__ = "wazuh_response_receipts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "nonce", name="uq_wazuh_response_receipt_tenant_nonce"),
    )

    id = Column(Integer, primary_key=True, index=True)
    receipt_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    request_id = Column(String, ForeignKey("containment_requests.request_id"), nullable=False, index=True)
    approval_id = Column(String, ForeignKey("containment_approvals.approval_id"), nullable=False, index=True)
    asset_id = Column(String, nullable=False, index=True)
    wazuh_agent_id = Column(String, nullable=False, index=True)
    action = Column(String, nullable=False, index=True)
    network_state = Column(String, nullable=False, index=True)
    command_fingerprint = Column(String(length=64), nullable=False, index=True)
    nonce = Column(String, nullable=False)
    observed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    received_at = Column(DateTime(timezone=True), nullable=False, index=True)
    signature = Column(String, nullable=False)
    signature_key_id = Column(String, nullable=False)


class ContainmentRequestRow(Base):
    """High-impact response intent; execution is impossible until a separate approval exists."""
    __tablename__ = "containment_requests"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key", name="uq_containment_tenant_idempotency"),)

    id = Column(Integer, primary_key=True, index=True)
    request_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    action = Column(String, nullable=False)
    target = Column(String, nullable=False, index=True)
    asset_id = Column(String, nullable=True, index=True)
    playbook_id = Column(String, nullable=True)
    requested_by = Column(String, nullable=False)
    requested_at = Column(DateTime(timezone=True), nullable=False, index=True)
    status = Column(String, nullable=False, default="requested", index=True)
    idempotency_key = Column(String, nullable=False)
    parameters = Column(JSONB, nullable=False)
    requires_approval = Column(Boolean, nullable=False, default=True)
    automatic_enforcement = Column(Boolean, nullable=False, default=False)


class ContainmentApprovalRow(Base):
    __tablename__ = "containment_approvals"

    id = Column(Integer, primary_key=True, index=True)
    approval_id = Column(String, unique=True, nullable=False, index=True)
    request_id = Column(String, ForeignKey("containment_requests.request_id"), nullable=False, unique=True, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    decision = Column(String, nullable=False)
    decided_by = Column(String, nullable=False)
    decided_at = Column(DateTime(timezone=True), nullable=False, index=True)
    reason = Column(String, nullable=False)


class ContainmentExecutionRow(Base):
    __tablename__ = "containment_executions"

    id = Column(Integer, primary_key=True, index=True)
    execution_id = Column(String, unique=True, nullable=False, index=True)
    request_id = Column(String, ForeignKey("containment_requests.request_id"), nullable=False, unique=True, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    approval_id = Column(String, ForeignKey("containment_approvals.approval_id"), nullable=False)
    adapter = Column(String, nullable=False)
    status = Column(String, nullable=False, index=True)
    executed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    verification = Column(JSONB, nullable=False)
    rollback_available = Column(Boolean, nullable=False, default=False)
    rolled_back = Column(Boolean, nullable=False, default=False)
    audit_record_hash = Column(String, nullable=True)


class ContainmentAuditRecordRow(Base):
    """Per-tenant chained audit evidence for containment lifecycle events."""
    __tablename__ = "containment_audit_records"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    record_id = Column(String, unique=True, nullable=False, index=True)
    timestamp = Column(String, nullable=False)
    actor_id = Column(String, nullable=True)
    action = Column(String, nullable=False, index=True)
    payload = Column(JSONB, nullable=False)
    previous_hash = Column(String, nullable=False)
    record_hash = Column(String, nullable=False, unique=True)
    signature = Column(String, nullable=True)
    signature_key_id = Column(String, nullable=True)


@event.listens_for(ContainmentAuditRecordRow, "before_update")
def _reject_containment_audit_update(_mapper, _connection, _target) -> None:
    raise RuntimeError("Containment audit records are immutable and cannot be updated through the application ORM.")


@event.listens_for(ContainmentAuditRecordRow, "before_delete")
def _reject_containment_audit_delete(_mapper, _connection, _target) -> None:
    raise RuntimeError("Containment audit records are immutable and cannot be deleted through the application ORM.")


class ForensicRecord(Base):
    __tablename__ = "forensic_records"
    id = Column(Integer, primary_key=True, index=True)
    record_id = Column(String, unique=True, nullable=False)
    tool_name = Column(String, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    results = Column(JSONB)

class Block(Base):
    __tablename__ = "blocks"
    id = Column(Integer, primary_key=True, index=True)
    index = Column(Integer, unique=True, nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    previous_hash = Column(String, nullable=False)
    block_hash = Column(String, unique=True, nullable=False)
    proof = Column(Integer, nullable=False)
    merkle_root = Column(String, nullable=True)

    transactions = relationship("Transaction", back_populates="block", cascade="all, delete-orphan")

    def to_dict(self):
        return {
            "id": self.id,
            "index": self.index,
            "timestamp": self.timestamp.isoformat(),
            "previous_hash": self.previous_hash,
            "block_hash": self.block_hash,
            "proof": self.proof,
            "merkle_root": self.merkle_root,
            "transactions": [tx.to_dict() for tx in self.transactions],
        }

class Transaction(Base):
    __tablename__ = "transactions"
    id = Column(Integer, primary_key=True, index=True)
    block_id = Column(Integer, ForeignKey("blocks.id"))
    sender = Column(String, nullable=False)
    recipient = Column(String, nullable=False)
    amount = Column(Float, nullable=False)
    data = Column(JSONB, nullable=True)
    attack_type = Column(String, nullable=True)
    confidence_score = Column(Float, nullable=True)
    alert_id = Column(Integer, ForeignKey("alerts.id"), nullable=True)
    normalized_event_id = Column(Integer, ForeignKey("normalized_events.id"), nullable=True)
    forensic_record_id = Column(Integer, ForeignKey("forensic_records.id"), nullable=True)
    data_type = Column(String, nullable=True)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    transaction_hash = Column(String, unique=True, nullable=False)

    block = relationship("Block", back_populates="transactions")
    alert = relationship("Alert")
    normalized_event = relationship("NormalizedEvent")
    forensic_record = relationship("ForensicRecord")

    def to_dict(self):
        return {
            "id": self.id,
            "sender": self.sender,
            "recipient": self.recipient,
            "amount": self.amount,
            "data": self.data,
            "attack_type": self.attack_type,
            "confidence_score": self.confidence_score,
            "alert_id": self.alert_id,
            "normalized_event_id": self.normalized_event_id,
            "forensic_record_id": self.forensic_record_id,
            "data_type": self.data_type,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
            "transaction_hash": self.transaction_hash,
        }

class Agent(Base):
    __tablename__ = "agents"
    id = Column(Integer, primary_key=True, index=True)
    public_key = Column(String, unique=True, nullable=False)
    public_key_fingerprint = Column(String, nullable=False)
    cert_serial = Column(String, nullable=False)
    role = Column(String, nullable=False)
    version = Column(String, nullable=False)
    location = Column(String, nullable=False)
    status = Column(String, nullable=False)
    last_seen = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    quarantined = Column(Boolean, default=True)
    configuration = Column(JSONB, nullable=True)
    os = Column(String, nullable=True)
    capabilities = Column(JSONB, nullable=True)
    last_reported_health = Column(JSONB, nullable=True)
    last_reported_errors = Column(JSONB, nullable=True)
    available_patches = Column(JSONB, nullable=True)
    last_patch_applied = Column(DateTime, nullable=True)
    self_healing_enabled = Column(Boolean, default=False)
    safe_mode_active = Column(Boolean, default=False)

class AgentCredential(Base):
    __tablename__ = "agent_credentials"
    id = Column(Integer, primary_key=True, index=True)
    agent_id = Column(Integer, ForeignKey("agents.id"))
    public_key_pem = Column(String, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    rotated_at = Column(DateTime, nullable=True)
    revoked_at = Column(DateTime, nullable=True)

class RevokedCertificate(Base):
    __tablename__ = "revoked_certificates"
    id = Column(Integer, primary_key=True, index=True)
    serial_number = Column(String, unique=True, index=True, nullable=False)
    revocation_date = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    reason = Column(String)

class PlaybookDB(Base):
    __tablename__ = "soar_playbooks"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, nullable=False)
    description = Column(String, nullable=True)
    trigger = Column(JSONB, nullable=False)
    steps = Column(JSONB, nullable=False)
    context = Column(JSONB, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc), onupdate=lambda: datetime.datetime.now(datetime.timezone.utc))

class PlaybookRunDB(Base):
    __tablename__ = "soar_playbook_runs"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()), unique=True, nullable=False)
    playbook_id = Column(Integer, ForeignKey("soar_playbooks.id"), nullable=False)
    playbook_name = Column(String, nullable=False)
    status = Column(String, nullable=False)
    triggered_by = Column(JSONB, nullable=False)
    start_time = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    end_time = Column(DateTime, nullable=True)
    current_context = Column(JSONB, nullable=False)
    
    playbook = relationship("PlaybookDB", backref="runs")
    execution_logs = relationship("PlaybookExecutionLogDB", back_populates="playbook_run", cascade="all, delete-orphan")

class PlaybookExecutionLogDB(Base):
    __tablename__ = "soar_playbook_execution_logs"
    id = Column(Integer, primary_key=True, index=True)
    playbook_run_id = Column(String, ForeignKey("soar_playbook_runs.id"), nullable=False)
    timestamp = Column(DateTime, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    step_action = Column(String, nullable=False)
    status = Column(String, nullable=False)
    details = Column(JSONB, nullable=True)
    output = Column(JSONB, nullable=True)

    playbook_run = relationship("PlaybookRunDB", back_populates="execution_logs")

async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """
    FastAPI dependency to get an async database session.
    Features automatic reconnect with exponential backoff on database down.
    """
    import asyncio
    env = os.getenv("ENVIRONMENT", "development").lower()
    max_attempts = 1 if env == "testing" else 5
    backoff = 0.5
    session = None
    for attempt in range(max_attempts):
        try:
            session = AsyncSessionLocal()
            await session.execute(text("SELECT 1"))
            break
        except Exception:
            if session:
                await session.close()
            if attempt == 4:
                raise
            await asyncio.sleep(backoff)
            backoff *= 2
            
    async with session:
        try:
            yield session
            await session.commit()
        except Exception as e:
            from fastapi import HTTPException
            if isinstance(e, HTTPException):
                raise
            await session.rollback()
            raise
        finally:
            await session.close()


def create_db_and_tables(engine_obj=None):
    """
    Creates all tables in the database.
    Supports both synchronous and asynchronous engines.
    """
    if engine_obj is None:
        engine_obj = sync_engine
        
    from sqlalchemy.ext.asyncio import AsyncEngine
    if isinstance(engine_obj, AsyncEngine):
        import asyncio
        async def _create_async():
            async with engine_obj.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                loop.create_task(_create_async())
            else:
                loop.run_until_complete(_create_async())
        except Exception:
            pass
    else:
        Base.metadata.create_all(bind=engine_obj)


# Test database engine and session factory for testing backward compatibility
test_db_url = "sqlite:///./test.db"
test_engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)


class IngestionDeadLetterRow(Base):
    """Durable broker failure evidence keyed by one source delivery; replay is always explicit."""

    __tablename__ = "ingestion_dead_letters"
    __table_args__ = (
        UniqueConstraint("topic", "partition", "offset", name="uq_ingestion_dead_letter_delivery"),
    )

    id = Column(Integer, primary_key=True, index=True)
    dead_letter_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=True, index=True)
    event_id = Column(String, nullable=True, index=True)
    topic = Column(String, nullable=False)
    partition = Column(Integer, nullable=False)
    offset = Column(Integer, nullable=False)
    message_hash = Column(String, nullable=False, index=True)
    payload = Column(JSONB, nullable=False)
    error_code = Column(String, nullable=False, index=True)
    error_type = Column(String, nullable=False)
    status = Column(String, nullable=False, default="open", index=True)
    attempt_count = Column(Integer, nullable=False, default=1)
    first_failed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    last_failed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    replayed_at = Column(DateTime(timezone=True), nullable=True)
    replayed_by = Column(String, nullable=True)


class GovernedCorrelationRuleRow(Base):
    """Tenant-owned deterministic correlation rule; no response action is persisted here."""

    __tablename__ = "governed_correlation_rules"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_governed_correlation_rule_tenant_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    rule_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    version = Column(String, nullable=False)
    name = Column(String, nullable=False)
    description = Column(String, nullable=False)
    event_types = Column(JSONB, nullable=False)
    predicates = Column(JSONB, nullable=False)
    severity = Column(String, nullable=False, index=True)
    mitre_techniques = Column(JSONB, nullable=False)
    mitre_tactics = Column(JSONB, nullable=False)
    correlation_key_fields = Column(JSONB, nullable=False)
    threshold = Column(Integer, nullable=False)
    window_seconds = Column(Integer, nullable=False)
    suppression_window_seconds = Column(Integer, nullable=False, default=900)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, index=True)


class GovernedCorrelationRuleRevisionRow(Base):
    """Immutable governed-correlation snapshot retained for analyst review and reproducible tests."""

    __tablename__ = "governed_correlation_rule_revisions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "rule_id", "version", name="uq_governed_correlation_rule_revision_version"),
    )

    id = Column(Integer, primary_key=True, index=True)
    revision_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    rule_id = Column(String, ForeignKey("governed_correlation_rules.rule_id"), nullable=False, index=True)
    version = Column(String, nullable=False)
    definition_fingerprint = Column(String(64), nullable=False, index=True)
    definition = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)


class CorrelationMatchEvidenceRow(Base):
    """One idempotent event-to-rule match used for bounded correlation threshold evidence."""

    __tablename__ = "correlation_match_evidence"
    __table_args__ = (
        UniqueConstraint("tenant_id", "rule_id", "event_id", name="uq_correlation_match_event"),
    )

    id = Column(Integer, primary_key=True, index=True)
    match_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    rule_id = Column(String, ForeignKey("governed_correlation_rules.rule_id"), nullable=False, index=True)
    event_id = Column(String, nullable=False, index=True)
    correlation_key = Column(String, nullable=False, index=True)
    matched_predicates = Column(JSONB, nullable=False)
    evaluated_at = Column(DateTime(timezone=True), nullable=False, index=True)
    detection_id = Column(String, nullable=True, index=True)


class ResponseAutomationPolicyRow(Base):
    """Policy that creates approval-required containment requests; it never executes an adapter."""

    __tablename__ = "response_automation_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_response_automation_policy_tenant_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    trigger_rule_ids = Column(JSONB, nullable=False)
    minimum_severity = Column(String, nullable=False)
    action = Column(String, nullable=False)
    target = Column(String, nullable=False)
    asset_id = Column(String, nullable=True)
    parameters = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class AutonomousDefensePolicyRow(Base):
    """Tenant-owned authority policy for evidence-grounded autonomous defense decisions."""

    __tablename__ = "autonomous_defense_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_autonomous_defense_policy_tenant_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    trigger_rule_ids = Column(JSONB, nullable=False)
    minimum_severity = Column(String, nullable=False)
    decision_mode = Column(String, nullable=False, index=True)
    minimum_confidence = Column(Float, nullable=False)
    minimum_evidence_count = Column(Integer, nullable=False)
    required_evidence_kinds = Column(JSONB, nullable=False)
    cooldown_seconds = Column(Integer, nullable=False)
    max_decisions_per_hour = Column(Integer, nullable=False)
    containment_action = Column(String, nullable=True)
    target = Column(String, nullable=True)
    asset_id = Column(String, nullable=True)
    parameters = Column(JSONB, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class AutonomousDefenseDecisionRow(Base):
    """Immutable evidence-grounded decision record; no row represents adapter execution."""

    __tablename__ = "autonomous_defense_decisions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "policy_id", "detection_id", "decision_hash", name="uq_autonomous_defense_decision"),
    )

    id = Column(Integer, primary_key=True, index=True)
    decision_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    policy_id = Column(String, ForeignKey("autonomous_defense_policies.policy_id"), nullable=False, index=True)
    detection_id = Column(String, nullable=False, index=True)
    rule_id = Column(String, nullable=False, index=True)
    severity = Column(String, nullable=False, index=True)
    confidence = Column(Float, nullable=False)
    decision_mode = Column(String, nullable=False, index=True)
    outcome = Column(String, nullable=False, index=True)
    evidence_ids = Column(JSONB, nullable=False)
    evidence_kinds = Column(JSONB, nullable=False)
    reasons = Column(JSONB, nullable=False)
    containment_request_id = Column(String, nullable=True, index=True)
    requires_human_approval = Column(Boolean, nullable=False, default=True)
    decision_hash = Column(String, nullable=False, index=True)
    decided_at = Column(DateTime(timezone=True), nullable=False, index=True)


@event.listens_for(AutonomousDefenseDecisionRow, "before_update")
def _reject_autonomous_decision_update(_mapper, _connection, _target) -> None:
    raise RuntimeError("Autonomous defense decisions are immutable and cannot be updated through the application ORM.")


@event.listens_for(AutonomousDefenseDecisionRow, "before_delete")
def _reject_autonomous_decision_delete(_mapper, _connection, _target) -> None:
    raise RuntimeError("Autonomous defense decisions are immutable and cannot be deleted through the application ORM.")


class DefensiveDatasetSourceRow(Base):
    """Operator-approved provenance for a sanitized defensive dataset source."""

    __tablename__ = "defensive_dataset_sources"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "source_fingerprint", name="uq_defensive_dataset_source"),
    )

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    source_type = Column(String, nullable=False, index=True)
    source_uri = Column(String, nullable=True)
    source_fingerprint = Column(String(64), nullable=False, index=True)
    license_reference = Column(String, nullable=True)
    operator_approved = Column(Boolean, nullable=False, default=False)
    license_reviewed = Column(Boolean, nullable=False, default=False)
    sanitization_attested = Column(Boolean, nullable=False, default=True)
    approved_by = Column(String, nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False)


class DefensiveDatasetVersionRow(Base):
    """Versioned sanitized corpus metadata without raw telemetry retention."""

    __tablename__ = "defensive_dataset_versions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", "version", name="uq_defensive_dataset_version"),
    )

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    source_id = Column(String, ForeignKey("defensive_dataset_sources.source_id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    version = Column(String, nullable=False)
    dataset_fingerprint = Column(String(64), nullable=False, index=True)
    intended_use = Column(String, nullable=False, index=True)
    sample_count = Column(Integer, nullable=False)
    attack_sample_count = Column(Integer, nullable=False)
    benign_sample_count = Column(Integer, nullable=False)
    training_split_count = Column(Integer, nullable=False)
    validation_split_count = Column(Integer, nullable=False)
    test_split_count = Column(Integer, nullable=False)
    sanitization_attested = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False)


class DefensiveDatasetSampleRow(Base):
    """One minimized, labelled, sanitized sample in a versioned defensive corpus."""

    __tablename__ = "defensive_dataset_samples"
    __table_args__ = (
        UniqueConstraint("dataset_id", "split", "source_record_fingerprint", name="uq_defensive_dataset_sample"),
    )

    id = Column(Integer, primary_key=True, index=True)
    sample_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    dataset_id = Column(String, ForeignKey("defensive_dataset_versions.dataset_id"), nullable=False, index=True)
    split = Column(String, nullable=False, index=True)
    label = Column(String, nullable=False, index=True)
    attack_family = Column(String, nullable=True)
    mitre_techniques = Column(JSONB, nullable=False)
    feature_payload = Column(JSONB, nullable=False)
    source_record_fingerprint = Column(String(64), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False)


class DefensiveEvaluationPolicyRow(Base):
    """Tenant-owned acceptance thresholds for advisory defensive model evaluation."""

    __tablename__ = "defensive_evaluation_policies"
    __table_args__ = (
        UniqueConstraint("tenant_id", "name", name="uq_defensive_evaluation_policy_tenant_name"),
    )

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    name = Column(String, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    minimum_precision = Column(Float, nullable=False)
    minimum_recall = Column(Float, nullable=False)
    maximum_false_positive_rate = Column(Float, nullable=False)
    minimum_attack_samples = Column(Integer, nullable=False)
    minimum_benign_samples = Column(Integer, nullable=False)
    require_test_split = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class DefensiveModelEvaluationRow(Base):
    """Immutable scored evaluation evidence for an advisory-only defensive model."""

    __tablename__ = "defensive_model_evaluations"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "policy_id", "dataset_id", "model_id", "model_version", "evaluation_fingerprint",
            name="uq_defensive_model_evaluation",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    evaluation_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    policy_id = Column(String, ForeignKey("defensive_evaluation_policies.policy_id"), nullable=False, index=True)
    dataset_id = Column(String, ForeignKey("defensive_dataset_versions.dataset_id"), nullable=False, index=True)
    dataset_version = Column(String, nullable=False)
    dataset_fingerprint = Column(String(64), nullable=False, index=True)
    model_id = Column(String, nullable=False, index=True)
    model_version = Column(String, nullable=False)
    evaluated_split = Column(String, nullable=False, index=True)
    true_positive = Column(Integer, nullable=False)
    false_positive = Column(Integer, nullable=False)
    true_negative = Column(Integer, nullable=False)
    false_negative = Column(Integer, nullable=False)
    precision = Column(Float, nullable=False)
    recall = Column(Float, nullable=False)
    false_positive_rate = Column(Float, nullable=False)
    status = Column(String, nullable=False, index=True)
    rejection_reasons = Column(JSONB, nullable=False)
    evaluation_fingerprint = Column(String(64), nullable=False, index=True)
    evaluated_at = Column(DateTime(timezone=True), nullable=False, index=True)
    advisory_only = Column(Boolean, nullable=False, default=True)
    requires_human_approval = Column(Boolean, nullable=False, default=True)
    automatic_enforcement = Column(Boolean, nullable=False, default=False)


@event.listens_for(DefensiveModelEvaluationRow, "before_update")
def _reject_defensive_model_evaluation_update(_mapper, _connection, _target) -> None:
    raise RuntimeError("Defensive model evaluations are immutable and cannot be updated through the application ORM.")


@event.listens_for(DefensiveModelEvaluationRow, "before_delete")
def _reject_defensive_model_evaluation_delete(_mapper, _connection, _target) -> None:
    raise RuntimeError("Defensive model evaluations are immutable and cannot be deleted through the application ORM.")


class AdvisoryModelAssessmentRow(Base):
    """Immutable advisory model output; no row can represent a response or enforcement command."""

    __tablename__ = "advisory_model_assessments"
    __table_args__ = (
        UniqueConstraint(
            "tenant_id", "detection_id", "model_id", "model_version", "assessment_fingerprint",
            name="uq_advisory_model_assessment",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    assessment_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    detection_id = Column(String, nullable=False, index=True)
    model_id = Column(String, nullable=False, index=True)
    model_version = Column(String, nullable=False)
    evaluation_id = Column(String, ForeignKey("defensive_model_evaluations.evaluation_id"), nullable=False, index=True)
    classification = Column(String, nullable=False, index=True)
    confidence = Column(Float, nullable=False)
    evidence_ids = Column(JSONB, nullable=False)
    reasons = Column(JSONB, nullable=False)
    recommended_mode = Column(String, nullable=False, index=True)
    assessment_fingerprint = Column(String(64), nullable=False, index=True)
    assessed_at = Column(DateTime(timezone=True), nullable=False, index=True)
    advisory_only = Column(Boolean, nullable=False, default=True)
    requires_human_approval = Column(Boolean, nullable=False, default=True)
    automatic_enforcement = Column(Boolean, nullable=False, default=False)


@event.listens_for(AdvisoryModelAssessmentRow, "before_update")
def _reject_advisory_model_assessment_update(_mapper, _connection, _target) -> None:
    raise RuntimeError("Advisory model assessments are immutable and cannot be updated through the application ORM.")


@event.listens_for(AdvisoryModelAssessmentRow, "before_delete")
def _reject_advisory_model_assessment_delete(_mapper, _connection, _target) -> None:
    raise RuntimeError("Advisory model assessments are immutable and cannot be deleted through the application ORM.")


class TelemetryReplicationTargetRow(Base):
    """Configured telemetry-only regional stream target; no response channel metadata is stored."""

    __tablename__ = "telemetry_replication_targets"
    __table_args__ = (
        UniqueConstraint("tenant_id", "target_region", "stream_name", name="uq_telemetry_replication_target"),
    )

    id = Column(Integer, primary_key=True, index=True)
    target_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    target_region = Column(String, nullable=False, index=True)
    stream_name = Column(String, nullable=False)
    enabled = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False)
    updated_at = Column(DateTime(timezone=True), nullable=False)


class TelemetryReplicationReceiptRow(Base):
    """One idempotent delivery receipt for a canonical telemetry envelope replicated to a regional target."""

    __tablename__ = "telemetry_replication_receipts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "target_id", "event_id", name="uq_telemetry_replication_event"),
    )

    id = Column(Integer, primary_key=True, index=True)
    receipt_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    target_id = Column(String, ForeignKey("telemetry_replication_targets.target_id"), nullable=False, index=True)
    event_id = Column(String, nullable=False, index=True)
    source_region = Column(String, nullable=False)
    target_region = Column(String, nullable=False)
    payload_hash = Column(String, nullable=False, index=True)
    status = Column(String, nullable=False, default="pending", index=True)
    attempt_count = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, index=True)
    delivered_at = Column(DateTime(timezone=True), nullable=True)
    error_code = Column(String, nullable=True)


class TelemetryAgentCredentialRow(Base):
    """Tenant-bound public-key identity that may sign telemetry, never response commands."""

    __tablename__ = "telemetry_agent_credentials"
    __table_args__ = (
        UniqueConstraint("tenant_id", "agent_id", "key_id", name="uq_telemetry_agent_credential"),
    )

    id = Column(Integer, primary_key=True, index=True)
    credential_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    key_id = Column(String, nullable=False, index=True)
    public_key_pem = Column(String, nullable=False)
    status = Column(String, nullable=False, default="active", index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    revoked_at = Column(DateTime(timezone=True), nullable=True)


@event.listens_for(TelemetryAgentCredentialRow, "before_update")
def _restrict_telemetry_credential_update(_mapper, _connection, target) -> None:
    state = inspect(target)
    for field in ("credential_id", "tenant_id", "agent_id", "key_id", "public_key_pem", "created_at"):
        if state.attrs[field].history.has_changes():
            raise RuntimeError("Telemetry credential identity fields are immutable through the application ORM.")
    status_history = state.attrs["status"].history
    revoked_history = state.attrs["revoked_at"].history
    if not status_history.has_changes() and not revoked_history.has_changes():
        return
    previous_status = status_history.deleted[0] if status_history.deleted else None
    if previous_status != "active" or target.status != "revoked" or target.revoked_at is None:
        raise RuntimeError("Telemetry credentials may only transition once from active to revoked.")


class TelemetrySignatureNonceRow(Base):
    """Immutable accepted signed-telemetry nonce preventing cross-restart replay."""

    __tablename__ = "telemetry_signature_nonces"
    __table_args__ = (
        UniqueConstraint("tenant_id", "agent_id", "key_id", "nonce", name="uq_telemetry_signature_nonce"),
    )

    id = Column(Integer, primary_key=True, index=True)
    nonce_record_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(UUID(as_uuid=True), ForeignKey("tenants.id"), nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    key_id = Column(String, nullable=False, index=True)
    nonce = Column(String, nullable=False)
    payload_sha256 = Column(String, nullable=False)
    signed_at = Column(DateTime(timezone=True), nullable=False)
    accepted_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


@event.listens_for(TelemetrySignatureNonceRow, "before_update")
def _reject_telemetry_nonce_update(_mapper, _connection, _target) -> None:
    raise RuntimeError("Accepted telemetry signature nonces are immutable and cannot be updated through the application ORM.")


@event.listens_for(TelemetrySignatureNonceRow, "before_delete")
def _reject_telemetry_nonce_delete(_mapper, _connection, _target) -> None:
    raise RuntimeError("Accepted telemetry signature nonces are immutable and cannot be deleted through the application ORM.")


class SiemLogRow(Base):
    """Tenant-scoped normalized SIEM log entry persisted across restarts."""

    __tablename__ = "siem_logs"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    source_format = Column(String, nullable=False, index=True)
    event_type = Column(String, nullable=False, index=True)
    severity = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=False, index=True)
    src_ip = Column(String, nullable=True, index=True)
    actor = Column(String, nullable=True, index=True)
    action = Column(String, nullable=True, index=True)
    message = Column(String, nullable=False, default="")
    attributes = Column(JSONB, nullable=False, default=dict)


class SiemRuleRow(Base):
    """Tenant-scoped custom Sigma-style SIEM detection rule."""

    __tablename__ = "siem_rules"
    __table_args__ = (UniqueConstraint("tenant_id", "rule_id", name="uq_siem_rule_tenant_rule_id"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    rule_id = Column(String, nullable=False, index=True)
    title = Column(String, nullable=False)
    severity = Column(String, nullable=False, default="medium")
    mitre_technique = Column(String, nullable=False, default="T1059")
    field_equals = Column(JSONB, nullable=False, default=dict)
    field_contains = Column(JSONB, nullable=False, default=dict)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class AgentInventoryRow(Base):
    """Tenant-scoped endpoint agent heartbeat & posture record."""

    __tablename__ = "agent_inventory"
    __table_args__ = (UniqueConstraint("tenant_id", "agent_id", name="uq_agent_inventory_tenant_agent"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=False)
    os_family = Column(String, nullable=False, default="linux")
    agent_version = Column(String, nullable=False, default="4.0.0")
    ip_address = Column(String, nullable=False, default="127.0.0.1")
    status = Column(String, nullable=False, default="online")
    listening_ports_json = Column(String, nullable=False, default="[]")
    last_seen = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class IngestionApiKeyRow(Base):
    """SHA-256-hashed tenant log-shipper API key (no plaintext secret stored)."""

    __tablename__ = "ingestion_keys"

    id = Column(Integer, primary_key=True, index=True)
    key_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    key_prefix = Column(String, nullable=False)
    key_digest = Column(String, nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    revoked = Column(Boolean, nullable=False, default=False)


class TenantUsageRow(Base):
    """Per-tenant metered ingestion and analysis counters."""

    __tablename__ = "tenant_usage"
    __table_args__ = (UniqueConstraint("tenant_id", "metric", name="uq_tenant_usage_metric"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    metric = Column(String, nullable=False, index=True)
    count = Column(Integer, nullable=False, default=0)


class WebhookConnectorRow(Base):
    """Tenant-scoped SSRF-guarded outbound webhook connector (stores SHA-256 secret digest only)."""

    __tablename__ = "webhook_connectors"

    id = Column(Integer, primary_key=True, index=True)
    webhook_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    provider = Column(String, nullable=False)
    url = Column(String, nullable=False)
    secret_digest = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class AuditChainBlockRow(Base):
    """Hash-linked immutable forensic/audit block per tenant."""

    __tablename__ = "audit_chain_blocks"
    __table_args__ = (UniqueConstraint("tenant_id", "block_index", name="uq_audit_chain_tenant_index"),)

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    block_index = Column(Integer, nullable=False, index=True)
    artifact_id = Column(String, nullable=False, index=True)
    payload_sha256 = Column(String, nullable=False)
    category = Column(String, nullable=False, default="forensic_evidence")
    previous_hash = Column(String, nullable=False)
    block_hash = Column(String, nullable=False, index=True)
    timestamp = Column(String, nullable=False)


class SegmentationPolicyRow(Base):
    """Tenant-scoped East-West micro-segmentation zone policy."""

    __tablename__ = "segmentation_policies"
    __table_args__ = (UniqueConstraint("tenant_id", "src_zone", "dst_zone", name="uq_seg_policy_zones"),)

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    src_zone = Column(String, nullable=False)
    dst_zone = Column(String, nullable=False)
    allowed_ports_json = Column(String, nullable=False, default="[]")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class RemediationActionRow(Base):
    """Human-approved, rollback-capable endpoint remediation request with audit-chain linkage."""

    __tablename__ = "remediation_actions"

    id = Column(Integer, primary_key=True, index=True)
    action_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    action_type = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    status = Column(String, nullable=False, default="pending_approval")
    requested_by = Column(String, nullable=False, default="operator")
    approved_by = Column(String, nullable=True)
    audit_block_hash = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class NetworkTrafficSnapshotRow(Base):
    """Per-agent inbound/outbound network connection and interface byte telemetry."""

    __tablename__ = "network_traffic_snapshots"

    id = Column(Integer, primary_key=True, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    agent_id = Column(String, nullable=False, index=True)
    hostname = Column(String, nullable=False)
    inbound_connections = Column(Integer, nullable=False, default=0)
    outbound_connections = Column(Integer, nullable=False, default=0)
    rx_bytes = Column(BigInteger, nullable=False, default=0)
    tx_bytes = Column(BigInteger, nullable=False, default=0)
    top_remote_ips_json = Column(String, nullable=False, default="[]")
    recorded_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class ServerIntegrationRow(Base):
    """Dashboard-managed server integration enrolled with a scoped ingestion key."""

    __tablename__ = "server_integrations"

    id = Column(Integer, primary_key=True, index=True)
    server_id = Column(String, unique=True, nullable=False, index=True)
    tenant_id = Column(String, nullable=False, index=True)
    name = Column(String, nullable=False)
    hostname = Column(String, nullable=False)
    ip_address = Column(String, nullable=False)
    os_family = Column(String, nullable=False, default="linux")
    environment = Column(String, nullable=False, default="production")
    ingest_key_id = Column(String, nullable=False)
    status = Column(String, nullable=False, default="enrolled")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


# ---------------------------------------------------------------------------
# Generic AI Agent Platform Models (PostgreSQL-first, tenant-scoped)
# ---------------------------------------------------------------------------


class AgentSessionRow(Base):
    """Persistent conversational and run session for generic AI agents."""

    __tablename__ = "agent_sessions"
    __table_args__ = (
        Index("ix_agent_sessions_tenant_status_updated", "tenant_id", "status", "updated_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(512), nullable=False)
    agent_key = Column(String(128), nullable=False, default="planner")
    status = Column(String(32), nullable=False, default="active")
    metadata_json = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class TaskSessionRow(Base):
    """Top-level generic AI agent task with resumable checkpoint state."""

    __tablename__ = "task_sessions"
    __table_args__ = (
        Index("ix_task_sessions_tenant_status_created", "tenant_id", "status", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_session_id = Column(UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(512), nullable=False)
    priority = Column(String(32), nullable=False, default="medium")
    status = Column(String(32), nullable=False, default="pending")
    progress = Column(Integer, nullable=False, default=0)
    agent_key = Column(String(128), nullable=False, default="planner")
    summary = Column(String, nullable=False, default="")
    checkpoint = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class TaskStepRow(Base):
    """Ordered execution step belonging to a task session."""

    __tablename__ = "task_steps"
    __table_args__ = (
        UniqueConstraint("task_id", "step_order", name="uq_task_steps_task_order"),
        Index("ix_task_steps_tenant_task", "tenant_id", "task_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    step_order = Column(Integer, nullable=False)
    title = Column(String(512), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    duration_ms = Column(Integer, nullable=True)
    note = Column(String, nullable=False, default="")
    output = Column(JSONB, nullable=False, default=dict)
    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)


class AgentStateRow(Base):
    """Durable key-value checkpoint state scoped to tenant and agent session."""

    __tablename__ = "agent_states"
    __table_args__ = (
        UniqueConstraint("tenant_id", "agent_session_id", "state_key", name="uq_agent_states_tenant_session_key"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_session_id = Column(UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    state_key = Column(String(256), nullable=False)
    state_value = Column(JSONB, nullable=False, default=dict)
    version = Column(Integer, nullable=False, default=1)
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class GraphNodeRow(Base):
    """Tenant-isolated relational graph node for workflow, knowledge, and attack-path graphs."""

    __tablename__ = "graph_nodes"
    __table_args__ = (
        UniqueConstraint("tenant_id", "graph_scope", "node_key", name="uq_graph_nodes_tenant_scope_key"),
        # Composite unique target enabling database-enforced tenant/scope FKs from graph_edges.
        UniqueConstraint("tenant_id", "graph_scope", "id", name="uq_graph_nodes_tenant_scope_id"),
        Index("ix_graph_nodes_tenant_scope_type", "tenant_id", "graph_scope", "node_type"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    graph_scope = Column(String(64), nullable=False, default="knowledge")
    node_key = Column(String(512), nullable=False)
    node_type = Column(String(64), nullable=False, default="entity")
    label = Column(String(512), nullable=False)
    risk_score = Column(Integer, nullable=True)
    evidence_ids = Column(JSONB, nullable=False, default=list)
    attributes = Column(JSONB, nullable=False, default=dict)
    position_x = Column(Float, nullable=True)
    position_y = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class GraphEdgeRow(Base):
    """Tenant-isolated directed edge with DB-level composite FKs enforcing tenant and scope consistency."""

    __tablename__ = "graph_edges"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "graph_scope", "source_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_edges_source_tenant_scope",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "graph_scope", "target_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_edges_target_tenant_scope",
        ),
        UniqueConstraint(
            "tenant_id",
            "graph_scope",
            "source_node_id",
            "target_node_id",
            "relation",
            name="uq_graph_edges_unique_relation",
        ),
        Index("ix_graph_edges_tenant_scope_source", "tenant_id", "graph_scope", "source_node_id"),
        Index("ix_graph_edges_tenant_scope_target", "tenant_id", "graph_scope", "target_node_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    graph_scope = Column(String(64), nullable=False, default="knowledge")
    source_node_id = Column(UUID(as_uuid=True), nullable=False)
    target_node_id = Column(UUID(as_uuid=True), nullable=False)
    relation = Column(String(128), nullable=False)
    weight = Column(Float, nullable=False, default=1.0)
    risk_score = Column(Integer, nullable=False, default=0)
    evidence_ids = Column(JSONB, nullable=False, default=list)
    attributes = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class ExecutionEventRow(Base):
    """Append-only execution and audit event stream for generic AI agent activity."""

    __tablename__ = "execution_events"
    __table_args__ = (
        Index("ix_execution_events_tenant_created", "tenant_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    level = Column(String(16), nullable=False, default="info")
    actor = Column(String(128), nullable=False)
    action = Column(String(128), nullable=False)
    message = Column(String, nullable=False, default="")
    payload = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


@event.listens_for(ExecutionEventRow, "before_update")
def _reject_execution_event_update(_mapper, _connection, _target) -> None:
    raise RuntimeError("execution_events are append-only and cannot be updated through the application ORM.")


@event.listens_for(ExecutionEventRow, "before_delete")
def _reject_execution_event_delete(_mapper, _connection, _target) -> None:
    raise RuntimeError("execution_events are append-only and cannot be deleted through the application ORM.")


class MemoryRecordRow(Base):
    """Tenant-scoped semantic, episodic, and procedural memory record."""

    __tablename__ = "memory_records"
    __table_args__ = (
        Index("ix_memory_records_tenant_type_updated", "tenant_id", "memory_type", "updated_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    source_session_id = Column(UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    memory_type = Column(String(32), nullable=False, default="semantic")
    title = Column(String(512), nullable=False)
    content = Column(String, nullable=False)
    tags = Column(JSONB, nullable=False, default=list)
    confidence = Column(Float, nullable=False, default=1.0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


# ---------------------------------------------------------------------------
# Autonomous Runtime Models (ARTEX-inspired Phase 1, PostgreSQL-first)
# ---------------------------------------------------------------------------


class AgentIntentRow(Base):
    """Structured planner intent queued for concurrent worker execution."""

    __tablename__ = "agent_intents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "task_id", "idempotency_key", name="uq_agent_intents_idempotency"),
        Index("ix_agent_intents_tenant_task_status", "tenant_id", "task_id", "status"),
        Index("ix_agent_intents_claim_order", "status", "priority", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_intent_id = Column(UUID(as_uuid=True), ForeignKey("agent_intents.id", ondelete="SET NULL"), nullable=True)
    idempotency_key = Column(String(256), nullable=False)
    intent_type = Column(String(64), nullable=False, default="execute_step")
    title = Column(String(512), nullable=False)
    objective = Column(String, nullable=False, default="")
    priority = Column(Integer, nullable=False, default=50)
    status = Column(String(32), nullable=False, default="pending")
    depends_on_json = Column("depends_on", JSONB, nullable=False, default=list)
    input_payload = Column(JSONB, nullable=False, default=dict)
    output_payload = Column(JSONB, nullable=False, default=dict)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    last_error = Column(String, nullable=True)
    next_retry_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class WorkerLeaseRow(Base):
    """Database-backed lease ensuring single-owner intent execution and crash recovery."""

    __tablename__ = "worker_leases"
    __table_args__ = (
        UniqueConstraint("intent_id", name="uq_worker_leases_intent"),
        Index("ix_worker_leases_expires_at", "expires_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    intent_id = Column(UUID(as_uuid=True), ForeignKey("agent_intents.id", ondelete="CASCADE"), nullable=False)
    worker_id = Column(String(128), nullable=False, index=True)
    lease_token = Column(String(128), nullable=False)
    acquired_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    heartbeat_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    expires_at = Column(DateTime(timezone=True), nullable=False)


class TaskCheckpointRow(Base):
    """Immutable snapshot checkpoint allowing task recovery after crashes or restarts."""

    __tablename__ = "task_checkpoints"
    __table_args__ = (
        UniqueConstraint("task_id", "sequence_no", name="uq_task_checkpoints_seq"),
        Index("ix_task_checkpoints_tenant_task", "tenant_id", "task_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    sequence_no = Column(Integer, nullable=False)
    task_status = Column(String(32), nullable=False)
    state_snapshot = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class GraphAnchorRow(Base):
    """Provenance anchor linking an Execution Graph node to a Context Graph entity."""

    __tablename__ = "graph_anchors"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "execution_scope", "execution_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_anchors_exec_node",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "context_scope", "context_node_id"],
            ["graph_nodes.tenant_id", "graph_nodes.graph_scope", "graph_nodes.id"],
            ondelete="CASCADE",
            name="fk_graph_anchors_ctx_node",
        ),
        UniqueConstraint(
            "tenant_id",
            "execution_node_id",
            "context_node_id",
            "anchor_type",
            name="uq_graph_anchors_pair",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_scope = Column(String(64), nullable=False, default="execution")
    execution_node_id = Column(UUID(as_uuid=True), nullable=False)
    context_scope = Column(String(64), nullable=False, default="context")
    context_node_id = Column(UUID(as_uuid=True), nullable=False)
    anchor_type = Column(String(64), nullable=False, default="derived_from")
    provenance_note = Column(String, nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class HumanInteractionRow(Base):
    """Human-in-the-loop clarification or confirmation request for an active task."""

    __tablename__ = "human_interactions"
    __table_args__ = (
        Index("ix_human_interactions_tenant_task_status", "tenant_id", "task_id", "status"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="CASCADE"), nullable=False, index=True)
    interaction_type = Column(String(32), nullable=False, default="clarification")
    question = Column(String, nullable=False)
    options_json = Column("options", JSONB, nullable=False, default=list)
    response_text = Column(String, nullable=True)
    status = Column(String(32), nullable=False, default="pending")
    responded_by = Column(String(128), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    responded_at = Column(DateTime(timezone=True), nullable=True)


class ProviderUsageRow(Base):
    """Tracks per-tenant LLM provider token usage, latency, and outcome."""

    __tablename__ = "provider_usage"
    __table_args__ = (
        Index("ix_provider_usage_tenant_created", "tenant_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    provider = Column(String(64), nullable=False)
    model = Column(String(128), nullable=False)
    role = Column(String(32), nullable=False, default="worker")
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Integer, nullable=False, default=0)
    status = Column(String(32), nullable=False, default="ok")
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class ToolExecutionRow(Base):
    """Auditable record of authorized productivity tool invocations."""

    __tablename__ = "tool_executions"
    __table_args__ = (
        Index("ix_tool_executions_tenant_task", "tenant_id", "task_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    task_id = Column(UUID(as_uuid=True), ForeignKey("task_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    intent_id = Column(UUID(as_uuid=True), ForeignKey("agent_intents.id", ondelete="SET NULL"), nullable=True)
    tool_id = Column(String(128), nullable=False, index=True)
    status = Column(String(32), nullable=False, default="completed")
    duration_ms = Column(Integer, nullable=False, default=0)
    input_payload = Column(JSONB, nullable=False, default=dict)
    output_payload = Column(JSONB, nullable=False, default=dict)
    error_message = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


# ---------------------------------------------------------------------------
# Phase 5: Agent Studio, Versions, Templates & Persistent Conversations
# ---------------------------------------------------------------------------


class AgentDefinitionRow(Base):
    """Persistent, tenant-scoped reusable AI agent definition."""

    __tablename__ = "agent_definitions"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_agent_definitions_tenant_id"),
        Index("ix_agent_definitions_tenant_status", "tenant_id", "status"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(256), nullable=False)
    description = Column(String, nullable=False, default="")
    category = Column(String(64), nullable=False, default="general")
    tags = Column(JSONB, nullable=False, default=list)
    system_instructions = Column(String, nullable=False, default="")
    model_provider = Column(String(64), nullable=True)
    model_name = Column(String(128), nullable=True)
    configuration = Column(JSONB, nullable=False, default=dict)
    status = Column(String(32), nullable=False, default="active")  # draft | active | archived
    current_version = Column(Integer, nullable=False, default=1)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class AgentVersionRow(Base):
    """Immutable configuration snapshot for an agent definition."""

    __tablename__ = "agent_versions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "agent_id"],
            ["agent_definitions.tenant_id", "agent_definitions.id"],
            ondelete="CASCADE",
            name="fk_agent_versions_tenant_agent",
        ),
        UniqueConstraint("agent_id", "version_number", name="uq_agent_versions_number"),
        Index("ix_agent_versions_tenant_agent", "tenant_id", "agent_id"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(UUID(as_uuid=True), nullable=False)
    version_number = Column(Integer, nullable=False)
    snapshot = Column(JSONB, nullable=False, default=dict)
    change_summary = Column(String(512), nullable=False, default="")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class AgentTemplateRow(Base):
    """Reusable tenant-owned or intentionally published agent template."""

    __tablename__ = "agent_templates"
    __table_args__ = (
        Index("ix_agent_templates_tenant_category", "tenant_id", "category"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(256), nullable=False)
    description = Column(String, nullable=False, default="")
    category = Column(String(64), nullable=False, default="productivity")
    visibility = Column(String(32), nullable=False, default="private")  # private | public
    configuration = Column(JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))


class AgentConversationRow(Base):
    """Persistent conversation linked to a tenant agent and existing AgentSessionRow."""

    __tablename__ = "agent_conversations"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_agent_conversations_tenant_id"),
        ForeignKeyConstraint(
            ["tenant_id", "agent_id"],
            ["agent_definitions.tenant_id", "agent_definitions.id"],
            ondelete="CASCADE",
            name="fk_agent_conversations_tenant_agent",
        ),
        Index("ix_agent_conversations_tenant_updated", "tenant_id", "updated_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    agent_id = Column(UUID(as_uuid=True), nullable=False)
    session_id = Column(UUID(as_uuid=True), ForeignKey("agent_sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    title = Column(String(512), nullable=False)
    status = Column(String(32), nullable=False, default="active")  # active | archived
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
        onupdate=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


class AgentMessageRow(Base):
    """Persistent message within a tenant-scoped agent conversation."""

    __tablename__ = "agent_messages"
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "conversation_id"],
            ["agent_conversations.tenant_id", "agent_conversations.id"],
            ondelete="CASCADE",
            name="fk_agent_messages_tenant_conv",
        ),
        Index("ix_agent_messages_conv_created", "conversation_id", "created_at"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4, nullable=False)
    tenant_id = Column(UUIDString(as_uuid=True), ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(UUID(as_uuid=True), nullable=False)
    role = Column(String(32), nullable=False)  # user | assistant | system
    content = Column(String, nullable=False)
    metadata_json = Column("metadata", JSONB, nullable=False, default=dict)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.datetime.now(datetime.timezone.utc))
