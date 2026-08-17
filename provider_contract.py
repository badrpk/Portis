from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
from pathlib import Path
from typing import Callable, Mapping, Protocol


def _hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class ProviderContractError(ValueError):
    pass


@dataclass(frozen=True)
class ProviderDefinition:
    provider_id: str
    category: str
    capabilities: tuple[str, ...]
    credential_fields: tuple[str, ...]
    required_fields: tuple[str, ...]
    optional_fields: tuple[str, ...] = ()
    transport: str = "native-http-json"
    enabled: bool = True


@dataclass(frozen=True)
class DeploymentRequest:
    provider_id: str
    artifact: str
    environment: str = "production"
    domain: str | None = None
    credential_refs: Mapping[str, str] | None = None
    options: Mapping[str, object] | None = None


@dataclass(frozen=True)
class DeploymentResult:
    provider_id: str
    status: str
    deployment_id: str
    url: str | None
    domain: str | None
    evidence: Mapping[str, object]


class ProviderAdapter(Protocol):
    def execute(self, request: DeploymentRequest) -> DeploymentResult: ...


class ProviderRegistry:
    def __init__(self) -> None:
        self._definitions: dict[str, ProviderDefinition] = {}
        self._adapters: dict[str, ProviderAdapter] = {}

    def register_definition(self, definition: ProviderDefinition) -> None:
        provider_id = definition.provider_id.strip().casefold()
        if not provider_id:
            raise ProviderContractError("provider_id is required")
        normalized = ProviderDefinition(
            provider_id=provider_id,
            category=definition.category.strip().casefold(),
            capabilities=tuple(sorted({x.strip().casefold() for x in definition.capabilities if x.strip()})),
            credential_fields=tuple(definition.credential_fields),
            required_fields=tuple(definition.required_fields),
            optional_fields=tuple(definition.optional_fields),
            transport=definition.transport,
            enabled=definition.enabled,
        )
        existing = self._definitions.get(provider_id)
        if existing and existing != normalized:
            raise ProviderContractError(f"provider already registered differently: {provider_id}")
        self._definitions[provider_id] = normalized

    def register_adapter(self, provider_id: str, adapter: ProviderAdapter) -> None:
        provider_id = provider_id.strip().casefold()
        if provider_id not in self._definitions:
            raise ProviderContractError(f"unknown provider: {provider_id}")
        self._adapters[provider_id] = adapter

    def definition(self, provider_id: str) -> ProviderDefinition:
        provider_id = provider_id.strip().casefold()
        try:
            return self._definitions[provider_id]
        except KeyError as exc:
            raise ProviderContractError(f"unknown provider: {provider_id}") from exc

    def providers(self) -> tuple[ProviderDefinition, ...]:
        return tuple(self._definitions[key] for key in sorted(self._definitions))

    def missing_fields(self, request: DeploymentRequest) -> tuple[str, ...]:
        definition = self.definition(request.provider_id)
        values = {
            "artifact": request.artifact,
            "environment": request.environment,
            "domain": request.domain,
            "credential_refs": request.credential_refs or {},
            "options": request.options or {},
        }
        missing: list[str] = []
        for field in definition.required_fields:
            value = values.get(field)
            if value is None or value == "" or value == {}:
                missing.append(field)
        credential_refs = dict(request.credential_refs or {})
        for field in definition.credential_fields:
            if not credential_refs.get(field):
                missing.append(f"credential:{field}")
        return tuple(missing)

    def execute(self, request: DeploymentRequest) -> DeploymentResult:
        provider_id = request.provider_id.strip().casefold()
        definition = self.definition(provider_id)
        if not definition.enabled:
            raise ProviderContractError(f"provider disabled: {provider_id}")
        missing = self.missing_fields(request)
        if missing:
            raise ProviderContractError("missing required fields: " + ", ".join(missing))
        adapter = self._adapters.get(provider_id)
        if adapter is None:
            raise ProviderContractError(f"provider adapter unavailable: {provider_id}")
        return adapter.execute(request)


class DeterministicDryRunAdapter:
    def execute(self, request: DeploymentRequest) -> DeploymentResult:
        artifact = str(Path(request.artifact))
        evidence = {
            "mode": "dry-run",
            "artifact": artifact,
            "environment": request.environment,
            "options": dict(request.options or {}),
            "credential_refs": sorted((request.credential_refs or {}).keys()),
        }
        deployment_id = _hash({
            "provider_id": request.provider_id.casefold(),
            "artifact": artifact,
            "environment": request.environment,
            "domain": request.domain,
            "evidence": evidence,
        })[:24]
        return DeploymentResult(
            provider_id=request.provider_id.casefold(),
            status="dry_run",
            deployment_id=deployment_id,
            url=None,
            domain=request.domain,
            evidence=evidence,
        )


def default_registry() -> ProviderRegistry:
    registry = ProviderRegistry()
    registry.register_definition(
        ProviderDefinition(
            provider_id="vercel",
            category="hosting",
            capabilities=("static_site_deploy", "production_deploy", "custom_domain"),
            credential_fields=("token",),
            required_fields=("artifact", "credential_refs"),
            optional_fields=("domain", "options"),
        )
    )
    registry.register_definition(
        ProviderDefinition(
            provider_id="cloudflare",
            category="hosting_dns",
            capabilities=("static_site_deploy", "dns_management", "custom_domain"),
            credential_fields=("api_token",),
            required_fields=("artifact", "credential_refs"),
            optional_fields=("domain", "options"),
        )
    )
    registry.register_definition(
        ProviderDefinition(
            provider_id="godaddy",
            category="dns_registrar",
            capabilities=("dns_management", "domain_management"),
            credential_fields=("api_key", "api_secret"),
            required_fields=("domain", "credential_refs"),
            optional_fields=("options",),
        )
    )
    registry.register_definition(
        ProviderDefinition(
            provider_id="porkbun",
            category="dns_registrar",
            capabilities=("dns_management", "domain_management"),
            credential_fields=("api_key", "secret_key"),
            required_fields=("domain", "credential_refs"),
            optional_fields=("options",),
        )
    )
    return registry
