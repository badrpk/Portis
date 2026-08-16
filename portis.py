from __future__ import annotations

from dataclasses import dataclass, asdict
import hashlib
import json
import re
from typing import Iterable


def _hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(',', ':'), ensure_ascii=False)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


_HOST_RE = re.compile(r'^(?=.{1,253}$)(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[A-Za-z]{2,63}$')


class PortisError(ValueError):
    pass


@dataclass(frozen=True)
class Service:
    name: str
    host: str
    upstream: str
    environment: str
    health_path: str = '/health'
    public: bool = True
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Deployment:
    deployment_id: str
    service: str
    revision: int
    image: str
    config: dict
    config_hash: str


class Portis:
    VALID_ENV = {'development', 'staging', 'production'}

    def __init__(self) -> None:
        self._services: dict[str, Service] = {}
        self._deployments: dict[str, list[Deployment]] = {}

    @staticmethod
    def _validate_host(host: str) -> str:
        host = host.strip().lower()
        if host == 'localhost':
            return host
        if not _HOST_RE.fullmatch(host):
            raise PortisError(f'invalid host: {host}')
        return host

    @staticmethod
    def _validate_upstream(upstream: str) -> str:
        upstream = upstream.strip()
        if not upstream.startswith(('http://', 'https://')):
            raise PortisError('upstream must use http:// or https://')
        if any(ch.isspace() for ch in upstream):
            raise PortisError('upstream must not contain whitespace')
        return upstream

    def register_service(
        self,
        *,
        name: str,
        host: str,
        upstream: str,
        environment: str = 'production',
        health_path: str = '/health',
        public: bool = True,
        tags: Iterable[str] = (),
    ) -> Service:
        name = name.strip()
        if not name:
            raise PortisError('service name is required')
        environment = environment.strip().lower()
        if environment not in self.VALID_ENV:
            raise PortisError(f'unsupported environment: {environment}')
        if not health_path.startswith('/'):
            raise PortisError('health_path must start with /')
        service = Service(
            name=name,
            host=self._validate_host(host),
            upstream=self._validate_upstream(upstream),
            environment=environment,
            health_path=health_path,
            public=bool(public),
            tags=tuple(sorted({t.strip().casefold() for t in tags if t.strip()})),
        )
        existing = self._services.get(name)
        if existing and existing != service:
            raise PortisError(f'service already exists with different definition: {name}')
        for other in self._services.values():
            if other.host == service.host and other.name != name:
                raise PortisError(f'host already owned by service: {other.name}')
        self._services[name] = service
        return service

    def services(self, *, environment: str | None = None, public_only: bool = False) -> list[Service]:
        rows = list(self._services.values())
        if environment:
            env = environment.strip().lower()
            rows = [s for s in rows if s.environment == env]
        if public_only:
            rows = [s for s in rows if s.public]
        return sorted(rows, key=lambda s: (s.environment, s.host, s.name))

    def deploy(self, service: str, *, image: str, config: dict | None = None) -> Deployment:
        if service not in self._services:
            raise PortisError(f'unknown service: {service}')
        image = image.strip()
        if not image or any(ch.isspace() for ch in image):
            raise PortisError('image must be a non-empty token')
        config = dict(config or {})
        config_hash = _hash(config)
        revisions = self._deployments.setdefault(service, [])
        revision = len(revisions) + 1
        deployment_id = _hash({
            'service': service,
            'revision': revision,
            'image': image,
            'config_hash': config_hash,
        })[:24]
        deployment = Deployment(
            deployment_id=deployment_id,
            service=service,
            revision=revision,
            image=image,
            config=config,
            config_hash=config_hash,
        )
        revisions.append(deployment)
        return deployment

    def deployment_history(self, service: str) -> tuple[Deployment, ...]:
        if service not in self._services:
            raise PortisError(f'unknown service: {service}')
        return tuple(self._deployments.get(service, []))

    def latest_deployment(self, service: str) -> Deployment | None:
        history = self.deployment_history(service)
        return history[-1] if history else None

    def manifest(self) -> dict:
        payload = {
            'services': [asdict(s) for s in self.services()],
            'deployments': {
                name: [asdict(d) for d in self._deployments.get(name, [])]
                for name in sorted(self._services)
            },
        }
        payload['manifest_hash'] = _hash(payload)
        return payload

    def veyron_routes(self) -> list[dict]:
        """Return declarative routes for a Veyron adapter; performs no network changes."""
        return [
            {
                'host': service.host,
                'upstream': service.upstream,
                'health_path': service.health_path,
                'service': service.name,
            }
            for service in self.services(public_only=True)
        ]
