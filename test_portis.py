import pytest

from portis import Portis, PortisError


def test_register_service_and_manifest_are_deterministic():
    p = Portis()
    p.register_service(name='api', host='api.example.com', upstream='http://127.0.0.1:8000')
    assert p.manifest()['manifest_hash'] == p.manifest()['manifest_hash']


def test_duplicate_host_is_rejected():
    p = Portis()
    p.register_service(name='a', host='api.example.com', upstream='http://127.0.0.1:8000')
    with pytest.raises(PortisError, match='host already owned'):
        p.register_service(name='b', host='api.example.com', upstream='http://127.0.0.1:9000')


def test_invalid_environment_is_rejected():
    p = Portis()
    with pytest.raises(PortisError):
        p.register_service(name='a', host='a.example.com', upstream='http://127.0.0.1:8000', environment='qa')


def test_environment_filtering():
    p = Portis()
    p.register_service(name='prod', host='prod.example.com', upstream='http://127.0.0.1:8000')
    p.register_service(name='stage', host='stage.example.com', upstream='http://127.0.0.1:9000', environment='staging')
    assert [s.name for s in p.services(environment='staging')] == ['stage']


def test_deployment_revisions_are_immutable_and_incrementing():
    p = Portis()
    p.register_service(name='api', host='api.example.com', upstream='http://127.0.0.1:8000')
    one = p.deploy('api', image='app:v1', config={'workers': 2})
    two = p.deploy('api', image='app:v2', config={'workers': 4})
    assert one.revision == 1
    assert two.revision == 2
    assert p.deployment_history('api') == (one, two)


def test_same_config_has_same_hash():
    p = Portis()
    p.register_service(name='api', host='api.example.com', upstream='http://127.0.0.1:8000')
    one = p.deploy('api', image='app:v1', config={'b': 2, 'a': 1})
    two = p.deploy('api', image='app:v2', config={'a': 1, 'b': 2})
    assert one.config_hash == two.config_hash


def test_private_service_not_in_veyron_routes():
    p = Portis()
    p.register_service(name='public', host='public.example.com', upstream='http://127.0.0.1:8000')
    p.register_service(name='internal', host='internal.example.com', upstream='http://127.0.0.1:9000', public=False)
    routes = p.veyron_routes()
    assert [r['service'] for r in routes] == ['public']


def test_invalid_upstream_is_rejected():
    p = Portis()
    with pytest.raises(PortisError):
        p.register_service(name='api', host='api.example.com', upstream='127.0.0.1:8000')


def test_unknown_deployment_service_is_rejected():
    with pytest.raises(PortisError):
        Portis().deploy('missing', image='app:v1')
