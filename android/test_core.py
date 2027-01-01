import os
import subprocess
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
src = root / "src/main/java/cn/bilidown/mobile"
bin_dir = Path(os.environ["JAVA_HOME"]) / "bin" if "JAVA_HOME" in os.environ else Path()
with tempfile.TemporaryDirectory() as output:
    subprocess.run([str(bin_dir/"javac"), "-encoding", "UTF-8", "-d", output,
                    src/"Transfer.java", src/"HttpGet.java", src/"VideoPages.java", src/"VideoLink.java", root/"tests/CoreChecks.java"], check=True)
    result = subprocess.run([str(bin_dir/"java"), "-cp", output, "cn.bilidown.mobile.CoreChecks"],
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    print(result.stdout.decode("utf-8", "replace").strip())
    result.check_returncode()
