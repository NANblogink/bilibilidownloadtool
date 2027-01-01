import argparse
import hashlib
import urllib.request
import os
from pathlib import Path
import re
import subprocess
import tempfile
import zipfile

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--deps", type=Path, help="Local directory for verified Maven archives")
parser.add_argument("--sdk", default=os.getenv("ANDROID_HOME") or os.getenv("ANDROID_SDK_ROOT"))
parser.add_argument("--platform", help="Path to android.jar (API 34)")
parser.add_argument("--jdk", default=os.getenv("JAVA_HOME"))
args = parser.parse_args()
if not args.sdk or not args.jdk:
    parser.error("Set ANDROID_HOME and JAVA_HOME or pass --sdk and --jdk")
sdk = Path(args.sdk).resolve()
jar = Path(args.platform or sdk / "platforms/android-34/android.jar").resolve()
tools = sdk / "build-tools/34.0.0"
jdk = Path(args.jdk).resolve() / "bin"
os.environ["JAVA_HOME"] = str(jdk.parent)
os.environ["PATH"] = str(jdk) + os.pathsep + os.environ["PATH"]
os.chdir(root)
manifest = root / "src/main/AndroidManifest.xml"
project = (root / "build.gradle").read_text("utf-8")
def setting(name):
    return re.search(r"(?m)^\s*" + name + r"\s+'?([\w.]+)", project)[1]

def run(*cmd):
    result = subprocess.run([str(x) for x in cmd], stderr=subprocess.STDOUT, stdout=subprocess.PIPE)
    if result.stdout:
        print(result.stdout.decode("gb18030" if os.name=="nt" else "utf-8", "replace"))
    if result.returncode:
        raise SystemExit(result.returncode)

out = root / "build"
out.mkdir(exist_ok=True)
deps = (args.deps or out / "deps").resolve()
deps.mkdir(parents=True, exist_ok=True)
def maven(path, digest, repo="https://repo.maven.apache.org/maven2/"):
    local = deps / path.split("/")[-1]
    if not local.exists():
        with urllib.request.urlopen(repo + path, timeout=120) as r:
            local.write_bytes(r.read())
    if hashlib.sha256(local.read_bytes()).hexdigest() != digest:
        raise SystemExit("Checksum mismatch: " + str(local))
    return local

shizuku = [
    maven("dev/rikka/shizuku/api/13.1.5/api-13.1.5.aar",
          "4def9bde498ef8626614c2fc5db9af4749c86f16f6c33e3f5658d35e70bab59b"),
    maven("dev/rikka/shizuku/provider/13.1.5/provider-13.1.5.aar",
          "b0f18cd9812464ec171c53cac93a819fe411718a3965c311f01eb4de265381b3"),
    maven("dev/rikka/shizuku/shared/13.1.5/shared-13.1.5.aar",
          "4659642c9339be0a26e9c65bb8648f7ad6d8f4a465f557993ccbc78802381635"),
    maven("dev/rikka/shizuku/aidl/13.1.5/aidl-13.1.5.aar",
          "33fe7191cdd69fcb66d649264f3b0c47acb2f3d6343afc05b98dbbff6f221963"),
]

sense = maven("com/geetest/sensebot/sensebot/4.4.2.1/sensebot-4.4.2.1.aar",
              "986af47d9da10d14f60b600ffb7a99bbce2c63b5b0c6a1ce0a38cba18fd0fc71")
okhttp = maven("com/squareup/okhttp3/okhttp/3.14.9/okhttp-3.14.9.jar",
               "2570fab55515cbf881d7a4ceef49fc515490bc027057e666776a2832465aeca0")
okio = maven("com/squareup/okio/okio/1.17.5/okio-1.17.5.jar",
             "19a7ff48d86d3cf4497f7f250fbf295f430c13a528dd5b7b203f821802b886ad")
qr = maven("com/google/zxing/core/3.5.3/core-3.5.3.jar",
           "8d8064c1636fdaef7189dd9055c7d59950a8940a12f2293956446ec3c109fd82")
aar = maven("com/moizhassan/ffmpeg/ffmpeg-kit-16kb/6.0.0/ffmpeg-kit-16kb-6.0.0.aar",
            "ff77ae6fb52b17e3aa29a493785498a91f83c73d1f1a9429b60e1f0f467d3b9d")
smart = maven("com/arthenica/smart-exception-java/0.2.1/smart-exception-java-0.2.1.jar",
              "5b96aaa5f191dedbef72fb0c38f1a2b01807920afc0d92a75a2acd6e0cc7703c")
common = maven("com/arthenica/smart-exception-common/0.2.1/smart-exception-common-0.2.1.jar",
               "1cad0fb4dfa01755a014331b5ed199281d2c3fab5aca5c9d7abd0b41d0ec3f7b")
d8 = maven("com/android/tools/r8/8.5.35/r8-8.5.35.jar",
           "4733945987ee0a840fafc34080b135259e01678412e07212b23f706334290294",
           "https://dl.google.com/dl/android/maven2/")
kit = deps / "ffmpeg-classes.jar"
with zipfile.ZipFile(aar) as archive:
    kit.write_bytes(archive.read("classes.jar"))
apk = out / ("BiliDown-" + setting("versionName") + "-debug.apk")
key = out / "local-debug.keystore"
with tempfile.TemporaryDirectory(dir=out) as d:
    work = Path(d)
    src = root / "src/main"
    classes = work / "classes"
    classes.mkdir()
    generated = work / "generated"
    generated.mkdir()
    xml = manifest.read_text("utf-8").replace("<manifest ", '<manifest package="' + setting("namespace") + '" ', 1)
    (work / "AndroidManifest.xml").write_text(xml, "utf-8")
    run(tools / "aapt2", "compile", "--dir", src / "res", "-o", work / "res.zip")
    gt = work / "geetest.jar"
    with zipfile.ZipFile(sense) as archive:
        gt.write_bytes(archive.read("classes.jar"))
        for name in archive.namelist():
            if name.startswith("res/") and not name.endswith("/"):
                archive.extract(name, work)
    run(tools / "aapt2", "compile", "--dir", work / "res", "-o", work / "gt.zip")
    libraries = [kit, smart, common, qr, gt, okhttp, okio]
    for lib in shizuku:
        target = work / (lib.stem + ".jar")
        with zipfile.ZipFile(lib) as archive:
            target.write_bytes(archive.read("classes.jar"))
        libraries.append(target)
    # Standalone SDK builds may only have android.jar without framework.aidl.
    framework = work / "framework.aidl"
    framework.write_text("parcelable android.os.ParcelFileDescriptor;\n", "utf-8")
    run(tools / "aidl", "-p" + str(framework), "-I" + str(src / "aidl"), "-o" + str(generated),
        src / "aidl/cn/bilidown/mobile/ICacheReader.aidl")
    base = work / "base.apk"
    run(tools / "aapt2", "link", "-I", jar, "-o", base, "--java", generated,
        "--min-sdk-version", setting("minSdk"), "--target-sdk-version", setting("targetSdk"),
        "--version-code", setting("versionCode"), "--version-name", setting("versionName"),
        "--extra-packages", "com.geetest.sdk", "--manifest", work / "AndroidManifest.xml", work / "gt.zip", work / "res.zip")
    run(jdk / "javac", "-encoding", "UTF-8", "-source", "8", "-target", "8",
        "-bootclasspath", str(jar) + os.pathsep + str(tools / "core-lambda-stubs.jar"), "-classpath", os.pathsep.join(map(str, libraries)), "-d", classes, *generated.rglob("*.java"), *(src/"java").rglob("*.java"))
    run(jdk / "jar", "cf", work / "compiled.jar", "-C", classes, ".")
    run(jdk / "java", "-cp", d8, "com.android.tools.r8.D8",
        "--lib", jar, "--min-api", setting("minSdk"), "--output", work, work / "compiled.jar", *libraries)
    with zipfile.ZipFile(base, "a", zipfile.ZIP_DEFLATED) as z:
        with zipfile.ZipFile(aar) as archive:
            for lib in archive.namelist():
                if lib.startswith("jni/") and lib.endswith(".so"):
                    z.writestr("lib/" + lib[4:], archive.read(lib))
        z.write(root / "licenses/Shizuku-API.txt", "assets/licenses/Shizuku-API.txt")
        for dex in work.glob("classes*.dex"):
            z.write(dex, dex.name)
    run(tools / "zipalign", "-f", "4", base, work / "aligned.apk")
    if not key.exists():
        run(jdk / "keytool", "-genkeypair", "-alias", "androiddebugkey", "-keyalg", "RSA",
            "-keysize", "2048", "-validity", "3650", "-keystore", key, "-storepass", "android",
            "-keypass", "android", "-dname", "CN=Android Debug,O=Android,C=US")
    signer = [jdk / "java", "-jar", tools / "lib/apksigner.jar"]
    run(*signer, "sign", "--ks", key, "--ks-pass", "pass:android", "--v4-signing-enabled",
        "false", "--out", apk, work / "aligned.apk")
    run(*signer, "verify", "--verbose", apk)
    print(apk)
