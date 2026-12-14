"""Launch only the synthetic Java fixture built by scripts/start-lab.ps1 -Verify."""
import os
import subprocess
import sys


def main():
    process = subprocess.Popen([os.environ["LAB_JAVA"], "@provider.txt"],
                               cwd=os.environ["LAB_JAVA_DIR"], stdout=subprocess.PIPE)
    try:
        for line in process.stdout:
            if line.startswith(b"PROVIDER_PORT="):
                os.environ["RELEASE_PROVIDER_PORT"] = str(int(line.split(b"=")[1]))
                return subprocess.call([sys.executable, "-m", "pytest", "-q",
                                        "backend/tests/release_provider_check.py", "--tb=short"])
        return 2
    finally:
        if process.poll() is None:
            process.terminate()
        process.wait(timeout=10)


if __name__=="__main__":
    sys.exit(main())
