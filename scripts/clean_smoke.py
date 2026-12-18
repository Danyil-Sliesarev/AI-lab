import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from urllib.error import URLError
from .smoke import check
from app.settings import Settings

def main():
    source = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as working:
        clone=Path(working)/"clone"
        subprocess.run(["git","clone","--quiet",str(source),str(clone)],check=True)
        for provider in ("mock","e5","e5"):
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port=sock.getsockname()[1]
            settings=Settings(port=port,provider=provider,app_version="clean-clone")
            env=os.environ | {"PORT":str(port),"HOST":"127.0.0.1","PROVIDER":provider,
                              "APP_VERSION":settings.app_version,"MODE":"dev","ACCESS_TOKEN":"demo-local",
                              "HF_HUB_OFFLINE":"1","PYTHONUTF8":"1"}
            process=subprocess.Popen([sys.executable,"run.py"],cwd=clone,env=env)
            try:
                for _ in range(120):
                    if process.poll() is not None:
                        raise RuntimeError("Server exited before smoke check")
                    try:
                        check(f"http://127.0.0.1:{port}",settings)
                        break
                    except URLError:
                        time.sleep(.25)
                else:
                    raise RuntimeError("Health startup timed out")
            finally:
                process.terminate()
                process.wait(timeout=10)

if __name__=="__main__":
    main()
