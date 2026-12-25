"""Policy-enforcing provider router with per-resident pins and switch logging."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from eddy.providers.base import DataClassification, ProviderAdapter, ProviderPolicyError
from eddy.storage.exhibition_db import ExhibitionStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ProviderRouter:
    """Routes stateless LLM calls without silent fallback across locality boundaries."""

    def __init__(
        self,
        providers: dict[str, ProviderAdapter],
        default_provider_id: str,
        *,
        orchestrator_provider_id: str | None = None,
    ) -> None:
        if default_provider_id not in providers:
            raise ValueError(f"Default provider {default_provider_id!r} not registered.")
        if orchestrator_provider_id is not None and orchestrator_provider_id not in providers:
            raise ValueError(
                f"Orchestrator provider {orchestrator_provider_id!r} not registered."
            )
        self.providers = dict(providers)
        self.default_provider_id = default_provider_id
        self.orchestrator_provider_id = orchestrator_provider_id
        self.resident_pins: dict[str, str] = {}

    def pin_resident(self, resident_id: str, provider_id: str) -> None:
        if provider_id not in self.providers:
            raise ValueError(f"Unknown provider {provider_id!r}.")
        self.resident_pins[resident_id] = provider_id

    def switch_default(self, new_provider_id: str) -> str:
        if new_provider_id not in self.providers:
            raise ValueError(f"Unknown provider {new_provider_id!r}.")
        old = self.default_provider_id
        self.default_provider_id = new_provider_id
        return old

    def switch_orchestrator(self, new_provider_id: str) -> str:
        if new_provider_id not in self.providers:
            raise ValueError(f"Unknown provider {new_provider_id!r}.")
        old = self.orchestrator_provider_id or self.default_provider_id
        self.orchestrator_provider_id = new_provider_id
        return old

    def resolve(
        self,
        resident_id: str | None,
        data_classification: DataClassification,
    ) -> ProviderAdapter:
        if resident_id:
            provider_id = self.resident_pins.get(resident_id, self.default_provider_id)
        else:
            provider_id = self.orchestrator_provider_id or self.default_provider_id
        adapter = self.providers[provider_id]
        if data_classification == "local_only" and adapter.capability.locality != "local":
            raise ProviderPolicyError(
                f"Cannot route local_only request for {resident_id or 'orchestrator'!r} "
                f"to non-local provider {provider_id!r} (locality={adapter.capability.locality})."
            )
        return adapter

    def record_switch(
        self,
        store: ExhibitionStore,
        run_id: str,
        *,
        scope: str,
        new_provider_id: str,
        reason: str = "",
        effective_at: str | None = None,
    ) -> dict:
        """Apply a routing switch and record a dated audit entry + public event."""
        if new_provider_id not in self.providers:
            raise ValueError(f"Unknown provider {new_provider_id!r}.")
        ts = effective_at or _utc_now()
        if scope == "default":
            old_provider = self.switch_default(new_provider_id)
        elif scope == "orchestrator":
            old_provider = self.switch_orchestrator(new_provider_id)
        else:
            old_provider = self.resident_pins.get(scope, self.default_provider_id)
            self.pin_resident(scope, new_provider_id)

        switch_id = f"sw-{uuid.uuid4().hex[:8]}"
        row = store.record_provider_switch(
            switch_id=switch_id,
            run_id=run_id,
            scope=scope,
            old_provider=old_provider,
            new_provider=new_provider_id,
            effective_at=ts,
            reason=reason,
        )
        store.append_event(
            event_id=f"evt-{switch_id}",
            action_id=f"act-{switch_id}",
            run_id=run_id,
            timestamp=ts,
            elapsed_seconds=0.0,
            event_type="provider_switched",
            actor_id=None if scope in ("default", "orchestrator") else scope,
            visibility="public",
            summary=f"Provider route switched ({scope}): {old_provider} -> {new_provider_id}.",
            payload=row,
        )
        return row
