from __future__ import annotations

import json
import sys

from provider_contract import (
    DeploymentRequest,
    DeterministicDryRunAdapter,
    ProviderContractError,
    default_registry,
)


def execute(payload: dict) -> dict:
    action = str(payload.get("action", "")).strip()

    registry = default_registry()

    if action == "providers":
        return {
            "status": "ok",
            "providers": [
                {
                    "provider_id": p.provider_id,
                    "category": p.category,
                    "capabilities": list(p.capabilities),
                    "credential_fields": list(p.credential_fields),
                    "required_fields": list(p.required_fields),
                    "optional_fields": list(p.optional_fields),
                    "transport": p.transport,
                    "enabled": p.enabled,
                }
                for p in registry.providers()
            ],
        }

    if action == "validate":
        request = DeploymentRequest(
            provider_id=str(payload.get("provider_id", "")),
            artifact=str(payload.get("artifact", "")),
            domain=payload.get("domain"),
            environment=str(
                payload.get("environment", "production")
            ),
            credential_refs=dict(
                payload.get("credential_refs") or {}
            ),
            options=dict(
                payload.get("options") or {}
            ),
        )

        missing = registry.missing_fields(request)

        return {
            "status": "ready" if not missing else "needs_input",
            "provider_id": request.provider_id,
            "missing_fields": list(missing),
        }

    if action == "dry_run":
        request = DeploymentRequest(
            provider_id=str(payload.get("provider_id", "")),
            artifact=str(payload.get("artifact", "")),
            domain=payload.get("domain"),
            environment=str(
                payload.get("environment", "production")
            ),
            credential_refs=dict(
                payload.get("credential_refs") or {}
            ),
            options=dict(
                payload.get("options") or {}
            ),
        )

        registry.register_adapter(
            request.provider_id,
            DeterministicDryRunAdapter(),
        )

        result = registry.execute(request)

        return {
            "status": result.status,
            "provider_id": result.provider_id,
            "deployment_id": result.deployment_id,
            "domain": result.domain,
            "evidence": result.evidence,
        }

    raise ProviderContractError(
        f"unsupported action: {action}"
    )


def main() -> int:
    try:
        payload = json.loads(sys.stdin.read())
        result = execute(payload)
    except Exception as exc:
        result = {
            "status": "error",
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
            },
        }

        print(
            json.dumps(
                result,
                sort_keys=True,
            )
        )

        return 1

    print(
        json.dumps(
            result,
            sort_keys=True,
        )
    )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
