"""Real loopback TLS/TCP + restricted MySQL + compiled Mobile TS client.

Synthetic fixtures only. No TLS trust-store changes, real users or providers.
"""
import ipaddress
import json
import shutil
import socket
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from sqlalchemy import event
from sqlalchemy.orm import Session

from server.api.deps import get_db
from server.api.routes import auth as auth_routes
from server.mcp import facts_v2
from server.security import admission
from server.services import auth_service
from tests.test_mcp_facts_v3_mysql import DAY, engine, sample  # noqa: F401
from tests.test_mobile_api import make_app
from tests.test_mobile_api_mysql import add_log

pytestmark = pytest.mark.mysql_integration
ROOT = Path(__file__).resolve().parents[1]


def tls_material(directory):
    now = datetime.now(timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Synthetic Mobile Test CA')])
    ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(minutes=1))
          .not_valid_after(now + timedelta(hours=1)).add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
          .sign(key, hashes.SHA256()))
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'localhost')]))
            .issuer_name(name).public_key(leaf_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.SubjectAlternativeName([x509.DNSName('localhost'), x509.IPAddress(ipaddress.ip_address('127.0.0.1'))]), critical=False)
            .sign(key, hashes.SHA256()))
    paths = [directory / name for name in ('ca.pem', 'server.pem', 'server.key')]
    paths[0].write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    paths[1].write_bytes(leaf.public_bytes(serialization.Encoding.PEM))
    paths[2].write_bytes(leaf_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    return paths


def test_mobile_typescript_client_real_https_mysql(sample, engine, monkeypatch, tmp_path):
    node = shutil.which('node')
    assert node, 'Node must be installed for the real Mobile client acceptance.'
    assert (ROOT / 'mobile/.test-build/services/api/client.js').is_file(), 'Run npm --prefix mobile run verify first.'
    db, users, log, activities = sample
    password = 'synthetic-tls-password-not-for-real-use'
    for user in users:
        user.password_hash = auth_service.hash_password(password)
    for index in range(24):
        add_log(db, users[0].id, DAY - timedelta(days=index % 7), 1)
    db.commit()
    monkeypatch.setattr(auth_service, 'signing_key', lambda: b'synthetic-mobile-https-only-key')
    monkeypatch.setattr(facts_v2, 'signing_key', lambda: b'synthetic-mobile-https-only-key')
    # This tests authentication/reads, not rate-limit middleware or production bootstrap.
    monkeypatch.setattr(admission, 'get_settings', lambda: SimpleNamespace(security_controls_enabled=False))
    app = make_app()
    app.include_router(auth_routes.router, prefix='/api')

    def request_db():
        with Session(engine) as connection:
            yield connection
    app.dependency_overrides[get_db] = request_db
    ca, certificate, key = tls_material(tmp_path)
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=0, ws='none',
        ssl_certfile=str(certificate), ssl_keyfile=str(key), access_log=False, log_level='critical'))
    statements = []

    def observed(connection, cursor, statement, parameters, context, many):
        statements.append(statement.strip().replace('`', ''))
    event.listen(engine, 'before_cursor_execute', observed)
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
        listener.listen(128)
        thread = threading.Thread(target=server.run, kwargs={'sockets': [listener]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 10
            while not server.started and thread.is_alive() and time.monotonic() < deadline:
                time.sleep(0.02)
            assert server.started, 'Loopback HTTPS test server failed to start.'
            payload = {'base': f'https://127.0.0.1:{port}/api', 'caPath': str(ca),
                'users': [{'id': user.id, 'username': user.username} for user in users], 'password': password,
                'start': str(DAY - timedelta(days=27)), 'end': str(DAY), 'recordRef': f'workout_log:{log.id}',
                'activityRef': f'external_activity:{activities[1].id}', 'mcpToken': auth_service.create_mcp_access_token(users[1])}
            result = subprocess.run([node, 'mobile/tools/verify-rest.cjs'], cwd=ROOT, input=json.dumps(payload),
                encoding='utf-8', capture_output=True, timeout=45)
            # The helper prints check names only, never credentials or response bodies.
            assert result.returncode == 0, result.stdout + result.stderr
            report = json.loads(result.stdout.strip())
            assert report['status'] == 'PASS'
            assert len(report['checks']) == 12
            assert report['uniRequest'] is False
            writes = [sql for sql in statements if sql.split(None, 1)[0].upper() not in {'SELECT', 'SHOW', 'SET'}]
            # The existing login contract updates only last_login_at. Mobile GETs
            # must not mutate training/health data or enqueue provider work.
            assert len(writes) == 2
            expected = f'UPDATE {users[0].__tablename__} SET last_login_at='
            assert all(sql.startswith(expected) and ' WHERE ' in sql for sql in writes)
        finally:
            server.should_exit = True
            thread.join(timeout=5)
            event.remove(engine, 'before_cursor_execute', observed)
            for artifact in (ca, certificate, key):
                artifact.unlink(missing_ok=True)
            assert not thread.is_alive(), 'Loopback test server did not stop.'
