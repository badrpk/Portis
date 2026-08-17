from portis_provider_cli import execute


def test_provider_listing():
    result = execute({
        "action": "providers",
    })

    assert result["status"] == "ok"

    ids = [
        row["provider_id"]
        for row in result["providers"]
    ]

    assert ids == [
        "cloudflare",
        "godaddy",
        "porkbun",
        "vercel",
    ]


def test_validate_reports_missing_fields():
    result = execute({
        "action": "validate",
        "provider_id": "vercel",
        "artifact": "/tmp/site",
    })

    assert result["status"] == "needs_input"
    assert "credential_refs" in result["missing_fields"]
    assert "credential:token" in result["missing_fields"]


def test_ready_request():
    result = execute({
        "action": "validate",
        "provider_id": "vercel",
        "artifact": "/tmp/site",
        "credential_refs": {
            "token": "secret://vercel/prod",
        },
    })

    assert result["status"] == "ready"
    assert result["missing_fields"] == []


def test_dry_run_never_returns_secret_value():
    result = execute({
        "action": "dry_run",
        "provider_id": "vercel",
        "artifact": "/tmp/site",
        "domain": "www.example.com",
        "credential_refs": {
            "token": "secret://vercel/prod",
        },
    })

    assert result["status"] == "dry_run"
    assert "secret://vercel/prod" not in str(result)
