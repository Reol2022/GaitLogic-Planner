"""Local-only smoke harness. Run with the project's Python and a MySQL 8 binary.
No application .env, existing DB, external provider, service install or app migrations.
"""
import datetime as dt
import ipaddress
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tempfile
import time

import pymysql
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.staticfiles import StaticFiles

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
mysql = Path(sys.argv[2]).resolve(strict=True)
port = 33971
password = secrets.token_hex(24)
admin_password = secrets.token_hex(30)
os.environ.update(MYSQL_HOST="127.0.0.1", MYSQL_PORT=str(port), MYSQL_USER="runner",
                  MYSQL_PASSWORD=password, MYSQL_DATABASE="gaitlogic_test",
                  JWT_SECRET_KEY=secrets.token_hex(40), APP_ENV="test",
                  GAITLOGIC_TEST_DATABASE_URL=f"mysql+pymysql://runner:{password}@127.0.0.1:{port}/gaitlogic_test?charset=utf8mb4")
if '--features' in sys.argv:
    os.environ.update(GILO_PLAN_ACTIONS_ENABLED="true",GILO_POST_RUN_ENABLED="true",
                      GARMIN_SYNC_ROLLOUT_MODE="all",MCP_TRAINING_PLAN_WRITE_ENABLED="true",
                      WORKOUT_IMPORT_ROLLOUT_MODE="all")
from planner_core.config import Settings, get_settings
Settings.model_config['env_file'] = None
cfg = get_settings()
assert cfg.mysql_database == 'gaitlogic_test' and cfg.mysql_port == port and cfg.mysql_host == '127.0.0.1'
assert not cfg.mcp_http_enabled
with tempfile.TemporaryDirectory(prefix="gaitlogic-ui-") as folder:
    tmp = Path(folder)
    args = [str(mysql), "--no-defaults", f"--basedir={mysql.parents[1]}", f"--datadir={tmp/'data'}"]
    subprocess.run(args + ["--initialize"], check=True, capture_output=True)
    init = tmp / "init.sql"
    init.write_text(f"""ALTER USER 'root'@'localhost' IDENTIFIED BY '{admin_password}';
CREATE DATABASE gaitlogic_test CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER 'runner'@'127.0.0.1' IDENTIFIED BY '{password}';
GRANT ALL ON gaitlogic_test.* TO 'runner'@'127.0.0.1';
""", encoding="ascii")
    db = subprocess.Popen(args + (["--console"] if os.name == "nt" else []) + ["--bind-address=127.0.0.1", "--mysqlx=OFF", "--skip-log-bin",
        f"--port={port}", f"--init-file={init}", "--innodb-buffer-pool-size=64M"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(80):
            if db.poll() is not None: raise RuntimeError('Test server startup failed')
            try:
                conn = pymysql.connect(host="127.0.0.1",port=port,user="runner",password=password,database="gaitlogic_test")
                conn.close()
                break
            except pymysql.MySQLError: time.sleep(.3)
        else: raise RuntimeError("Local MySQL did not become ready")
        init.unlink()
        from planner_core.database.base import Base
        from planner_core.database.session import engine
        from server.main import app
        assert engine.url.database == "gaitlogic_test" and engine.url.port == port
        Base.metadata.create_all(engine)
        print("Isolated FastAPI, MySQL tables", len(Base.metadata.tables),flush=True)
        app.mount("/",StaticFiles(directory=root/"dist/build/h5",html=True),name="h5")
        key = rsa.generate_private_key(public_exponent=65537,key_size=2048)
        subject = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,"localhost")])
        now = dt.datetime.now(dt.timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
          .serial_number(x509.random_serial_number()).not_valid_before(now-dt.timedelta(minutes=5))
          .not_valid_after(now+dt.timedelta(hours=3)).add_extension(x509.SubjectAlternativeName(
          [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),critical=False).sign(key,hashes.SHA256()))
        (tmp/'cert').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
        (tmp/'key').write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1",port=18731,access_log=False,
            ssl_keyfile=str(tmp/'key'),ssl_certfile=str(tmp/'cert')))
        import threading
        def monitor():
            for _ in range(5400):
                if (root/'dist'/'.stop').exists():
                    (root/'dist'/'.stop').unlink()
                    break
                time.sleep(1)
            server.should_exit = True
        threading.Thread(target=monitor,daemon=True).start()
        server.run()
    finally:
        if db.poll() is None:
            try:
                with pymysql.connect(host='127.0.0.1', port=port, user='root', password=admin_password,
                                     connect_timeout=4,read_timeout=8) as admin:
                    with admin.cursor() as cursor:
                        cursor.execute('SELECT @@datadir')
                        if Path(cursor.fetchone()[0]).resolve() != (tmp / 'data').resolve():
                            raise RuntimeError('Unexpected test data directory')
                        cursor.execute('SHUTDOWN')
                db.wait(timeout=20)
            except (pymysql.MySQLError,subprocess.TimeoutExpired):
                if db.poll() is None:
                    if os.name == 'nt':
                        subprocess.run(['taskkill','/pid',str(db.pid),'/t','/f'],check=True)
                    else:
                        db.terminate()
        db.wait(timeout=20)
        # The Windows supervisor may exit before the child releases InnoDB files.
        if os.name == 'nt':
            time.sleep(2)
