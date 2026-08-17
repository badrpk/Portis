import pytest

from provider_contract import (
    DeploymentRequest,
    DeterministicDryRunAdapter,
    ProviderContractError,
    default_registry,
)


def test_default_registry_contains_core_providers():
    registry = default_registry()
    assert [p.provider_id for p in registry.providers()] == [
        "cloudflare",
        "godaddy",
        "porkbun",
        "vercel",
    ]


def test_vercel_missing_token_is_deterministic():
    registry = default_registry()
    request = DeploymentRequest(
        provider_id="vercel",
        artifact="/tmp/site",
    )
    assert registry.missing_fields(request) == (
        "credential_refs",
        "credential:token",
    )


def test_dns_provider_requires_domain_and_credentials():
    registry = default_registry()
    request = DeploymentRequest(
        provider_id="porkbun",
        artifact="",
    )
    assert registry.missing_fields(request) == (
        "domain",
        "credential_refs",
        "credential:api_key",
        "credential:secret_key",
    )


def test_dry_run_uses_secret_names_not_secret_values():
    registry = default_registry()
    registry.register_adapter("vercel", DeterministicDryRunAdapter())
    request = DeploymentRequest(
        provider_id="vercel",
        artifact="/tmp/site",
        credential_refs={"token": "secret://vercel/prod"},
        domain="www.example.com",
    )
    result = registry.execute(request)
    assert result.status == "dry_run"
    assert result.provider_id == "vercel"
    assert result.domain == "www.example.com"
    assert result.evidence["credential_refs"] == ["token"]
    assert "secret://vercel/prod" not in str(result.evidence)


def test_dry_run_is_deterministic():
    registry = default_registry()
    registry.register_adapter("vercel", DeterministicDryRunAdapter())
    request = DeploymentRequest(
        provider_id="vercel",
        artifact="/tmp/site",
        credential_refs={"token": "secret://vercel/prod"},
    )
    one = registry.execute(request)
    two = registry.execute(request)
    assert one.deployment_id == two.deployment_id


def test_execute_without_adapter_is_explicitly_unavailable():
    registry = default_registry()
    request = DeploymentRequest(
        provider_id="vercel",
        artifact="/tmp/site",
        credential_refs={"token": "secret://vercel/prod"},
    )
    with pytest.raises(ProviderContractError, match="provider adapter unavailable"):
        registry.execute(request)
