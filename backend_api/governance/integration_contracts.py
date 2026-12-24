"""Phase V3: Versioned Defence Integration Contracts (Simulation-Only Adapters).

Defines strict capability contracts so future authorized integrations can be
plugged in cleanly while making it structurally impossible for a simulated
adapter to claim a real-world enforcement action occurred.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

IntegrationMode = Literal["simulation_only", "read_only_contract", "live_disabled"]


class SimulationInvariantViolationError(ValueError):
    """Raised when a simulated adapter attempts to claim real-world enforcement."""


@dataclass(frozen=True)
class IntegrationContract:
    contract_id: str
    version: str
    kind: Literal["telemetry_source", "response_adapter"]
    mode: IntegrationMode
    requires_human_approval: bool
    tenant_scoped: bool = True
    is_simulated: bool = True
    enforcement_enabled: bool = False
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    limitations: str = "Simulation-only contract; no live infrastructure access."

    def validate_outcome(self, *, is_simulated: bool, enforcement_executed: bool) -> None:
        if self.mode == "simulation_only":
            if not is_simulated or enforcement_executed:
                raise SimulationInvariantViolationError(
                    f"Contract '{self.contract_id}' is simulation_only and cannot claim live enforcement."
                )

    def to_dict(self) -> dict[str, Any]:
        return {
            "contract_id": self.contract_id,
            "version": self.version,
            "kind": self.kind,
            "mode": self.mode,
            "requires_human_approval": self.requires_human_approval,
            "tenant_scoped": self.tenant_scoped,
            "is_simulated": self.is_simulated,
            "enforcement_enabled": self.enforcement_enabled,
            "capabilities": list(self.capabilities),
            "limitations": self.limitations,
        }


BUILTIN_INTEGRATION_CONTRACTS: tuple[IntegrationContract, ...] = (
    IntegrationContract(
        contract_id="telemetry.synthetic_fixture",
        version="1.0.0",
        kind="telemetry_source",
        mode="simulation_only",
        requires_human_approval=False,
        is_simulated=True,
        enforcement_enabled=False,
        capabilities=("ingest_synthetic_events", "normalize_timestamps", "emit_provenance_hash"),
        limitations="Offline synthetic fixtures only; zero live packet or endpoint capture.",
    ),
    IntegrationContract(
        contract_id="telemetry.authorized_import",
        version="1.0.0",
        kind="telemetry_source",
        mode="read_only_contract",
        requires_human_approval=True,
        is_simulated=True,
        enforcement_enabled=False,
        capabilities=("validate_schema", "tenant_scope_tagging", "provenance_tracking"),
        limitations="Interface contract only; no live external connector is enabled.",
    ),
    IntegrationContract(
        contract_id="response.simulation_ledger",
        version="1.0.0",
        kind="response_adapter",
        mode="simulation_only",
        requires_human_approval=True,
        is_simulated=True,
        enforcement_enabled=False,
        capabilities=("record_simulated_outcome", "emit_audit_event", "simulated_verification"),
        limitations="Records tabletop outcomes only; never modifies hosts, firewalls, or accounts.",
    ),
)


def list_integration_contracts() -> list[dict[str, Any]]:
    return [c.to_dict() for c in BUILTIN_INTEGRATION_CONTRACTS]
