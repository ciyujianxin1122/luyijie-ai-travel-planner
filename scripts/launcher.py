# -*- coding: utf-8 -*-
"""开发环境一键启动器：检查依赖 → 起 Flask → 起 cloudflared 隧道 → 打印访问地址。

设计要点（对应「关闭即全部退出」的需求）：
- 用 Windows Job Object 设置 JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE，把本进程加入该 Job。
  子进程会继承 Job 成员身份，因此无论窗口被 Ctrl+C 还是右上角 × 直接关闭，
  只要启动器进程消失，Job 句柄随之关闭，操作系统会连带结束 Flask 与 cloudflared，
  公网地址立即失效，不会留下后台进程。
- 启动器自身也监听 Ctrl+C / SIGTERM，正常退出时先温和终止两个子进程。

用法：
    python scripts/launcher.py            # 本地 + 公网隧道
    python scripts/launcher.py --local    # 只起本地服务
    python scripts/launcher.py --port 5001
"""
import argparse
import atexit
import ctypes
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

LOG_DIR = ROOT / "logs"
TUNNEL_RE = re.compile(r"https://[a-z0-9\-]+\.trycloudflare\.com")

CF_CANDIDATES = [
    ROOT / "tools" / "cloudflared.exe",
    ROOT / "cloudflared.exe",
    Path.home() / "Downloads" / "cloudflared.exe",
    Path.home() / ".cloudflared" / "cloudflared.exe",
]


# ---------- 控制台输出 ----------
def title(text):
    print()
    print("=" * 64)
    print(f"  {text}")
    print("=" * 64, flush=True)


def step(icon, text):
    print(f"  [{icon}] {text}" if icon.strip() else f"       {text}", flush=True)


# ---------- Windows Job Object：父进程消失 → 子进程全灭 ----------
def install_kill_on_close_job():
    """把当前进程绑定到 kill-on-close 的 Job 上，子进程自动继承。失败则静默降级。"""
    if os.name != "windows":
        return False
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        # x64 下句柄是 64 位指针，必须显式声明参数类型，否则会被截断成 32 位
        kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        kernel32.SetInformationJobObject.argtypes = [
            ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
        kernel32.SetInformationJobObject.restype = ctypes.c_int
        kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        kernel32.AssignProcessToJobObject.restype = ctypes.c_int
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p

        class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_longlong),
                ("PerJobUserTimeLimit", ctypes.c_longlong),
                ("LimitFlags", ctypes.c_ulong),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", ctypes.c_ulong),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", ctypes.c_ulong),
                ("SchedulingClass", ctypes.c_ulong),
            ]

        class IO_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("ReadOperationCount", ctypes.c_ulonglong),
                ("WriteOperationCount", ctypes.c_ulonglong),
                ("OtherOperationCount", ctypes.c_ulonglong),
                ("ReadTransferCount", ctypes.c_ulonglong),
                ("WriteTransferCount", ctypes.c_ulonglong),
                ("OtherTransferCount", ctypes.c_ulonglong),
            ]

        class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
                ("IoInfo", IO_COUNTERS),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return False

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        info.BasicLimitInformation.LimitFlags = 0x2000  # KILL_ON_JOB_CLOSE
        if not kernel32.SetInformationJobObject(
                job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            return False

        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        if not kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess()):
            return False
        return True
    except Exception:
        return False


# ---------- 进程管理 ----------
class Runner:
    def __init__(self):
        self.flask = None
        self.tunnel = None
        self.watchdog = None
        self.logs = []

    def start_watchdog(self):
        """脱离控制台的独立看门狗：本进程一消失，它负责结束 Flask 与 cloudflared。"""
        children = [p.pid for p in (self.flask, self.tunnel) if p]
        if not children:
            return None
        flags = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
        self.watchdog = subprocess.Popen(
            [sys.executable, str(ROOT / "scripts" / "watchdog.py"),
             str(os.getpid())] + [str(pid) for pid in children],
            cwd=str(ROOT), creationflags=flags,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return self.watchdog

    def _open_log(self, name):
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        fh = open(LOG_DIR / name, "w", encoding="utf-8", errors="replace")
        self.logs.append(fh)
        return fh

    def start_flask(self, port):
        env = dict(os.environ)
        env["PORT"] = str(port)
        env["FLASK_DEBUG"] = "0"
        env["PYTHONIOENCODING"] = "utf-8"
        out = self._open_log("flask.log")
        self.flask = subprocess.Popen(
            [sys.executable, str(ROOT / "app.py")],
            cwd=str(ROOT), env=env,
            stdout=out, stderr=subprocess.STDOUT,
        )
        return self.flask

    def start_tunnel(self, port):
        cf = next((p for p in CF_CANDIDATES if p.is_file()), None)
        if not cf:
            return None, None
        out = self._open_log("tunnel.log")
        self.tunnel = subprocess.Popen(
            [str(cf), "tunnel", "--url", f"http://127.0.0.1:{port}"],
            cwd=str(ROOT),
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1, encoding="utf-8", errors="replace",
        )
        # 把 cloudflared 日志同时写文件 + 抓取公网地址
        url_box = {}
        ready = threading.Event()

        def pump():
            try:
                for line in self.tunnel.stdout:
                    out.write(line)
                    out.flush()
                    if not url_box:
                        m = TUNNEL_RE.search(line)
                        if m:
                            url_box["url"] = m.group(0)
                            ready.set()
            finally:
                ready.set()

        threading.Thread(target=pump, daemon=True).start()
        ready.wait(timeout=35)
        return self.tunnel, url_box.get("url")

    def stop(self, quiet=False):
        for proc, name in ((self.flask, "Flask"), (self.tunnel, "cloudflared")):
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                if not quiet:
                    step("..", f"{name} 已停止")
        for fh in self.logs:
            try:
                fh.close()
            except Exception:
                pass
        self.logs.clear()


def wait_health(port, timeout=60):
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health",
                                        timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def check_deps():
    """检查关键第三方包，缺失则调用 pip 安装一次。"""
    probe = ("flask", "requests", "numpy", "qrcode", "PIL")
    missing = []
    for mod in probe:
        try:
            __import__(mod)
        except ImportError:
            missing.append(mod)
    if not missing:
        return True, []
    step("!!", f"缺少依赖：{', '.join(missing)}，正在安装…")
    req = ROOT / "requirements.txt"
    code = subprocess.call(
        [sys.executable, "-m", "pip", "install", "-q", "-r", str(req)],
        cwd=str(ROOT),
    )
    return code == 0, missing


def read_env_key():
    """从 .env / 环境变量确认 API Key 是否存在。"""
    import config  # 触发 backend/config.py 中的 _load_dotenv()
    return config.API_KEY, config.SEED_ADMIN, config.SEED_USER


def main():
    parser = argparse.ArgumentParser(description="旅迹·开发环境一键启动")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--local", action="store_true", help="只启动本地服务，不开公网隧道")
    args = parser.parse_args()

    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    try:
        # 指定 errors 兜底：即使控制台码页不含某个符号也不会整体报错
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

    title("旅迹 · AI 旅行规划师 — 开发环境启动")

    # 1) 隔离保障：父进程消失时子进程全部结束
    guarded = install_kill_on_close_job()
    step("OK" if guarded else "..", "进程守护：" +
         ("Job 已绑定" if guarded else "独立看门狗兜底（关闭窗口一样会结束全部子进程）"))

    runner = Runner()
    atexit.register(runner.stop, True)

    def on_signal(signum, frame):
        title("正在关闭")
        runner.stop()
        print("  公网地址已失效，后台进程已清理。")
        sys.exit(0)

    signal.signal(signal.SIGINT, on_signal)
    try:
        signal.signal(signal.SIGTERM, on_signal)
    except Exception:
        pass

    # 2) 依赖与密钥
    ok, missing = check_deps()
    step("OK" if ok else "XX ", "Python 依赖" + ("齐全" if ok else f"安装失败：{missing}"))
    if not ok:
        input("\n  按回车退出…")
        return

    key, seed_admin, seed_user = read_env_key()
    port = args.port or int(os.environ.get("PORT", "5000"))
    if key:
        step("OK", f"API Key 已加载（{key[:6]}…{key[-4:]}）")
    else:
        step("!!", "未配置 DASHSCOPE_API_KEY：网页能打开，但规划/评审不可用")
        step("", "请在项目根目录 .env 中填写，或运行前设置环境变量")

    # 3) 起 Flask
    title("启动服务")
    runner.start_flask(port)
    step("..", f"Flask 进程已拉起（PID {runner.flask.pid}），等待就绪…")
    if not wait_health(port):
        step("XX", "Flask 60 秒内未就绪，请查看 logs\\flask.log")
        runner.stop()
        input("\n  按回车退出…")
        return
    step("OK", f"Flask 就绪：http://127.0.0.1:{port}")

    # 4) 起隧道
    public_url = None
    if args.local:
        step("..", "已跳过公网隧道（--local）")
    else:
        tunnel, public_url = runner.start_tunnel(port)
        if not tunnel:
            step("!!", "未找到 tools/cloudflared.exe，仅本地可用")
            step("", "下载后放入 tools/ 目录即可开启公网访问")
        elif public_url:
            step("OK", f"公网隧道已建立：{public_url}")
        else:
            step("!!", "隧道未返回地址，请查看 logs\\tunnel.log")

    # 4.5) 起看门狗：保证窗口被直接关闭时子进程也会被回收
    runner.start_watchdog()

    # 5) 汇总信息
    title("运行中 · 可以开始演示了")
    print(f"  本地访问    http://127.0.0.1:{port}", flush=True)
    if public_url:
        print(f"  公网访问    {public_url}", flush=True)
    print()
    print(f"  管理员账号  {seed_admin['username']} / {seed_admin['password']}")
    print(f"  普通账号    {seed_user['username']} / {seed_user['password']}")
    print()
    print("  运行日志    logs\\flask.log  logs\\tunnel.log")
    print("  " + "-" * 56)
    print("  关闭方式：按 Ctrl+C，或直接关闭本窗口。")
    print("  两种方式都会结束 Flask 与隧道，公网地址立即失效。")
    print("=" * 64)
    print(flush=True)

    # 6) 前台值守
    try:
        while True:
            time.sleep(1)
            if runner.flask.poll() is not None:
                step("!!", "Flask 进程已退出，详见 logs\\flask.log")
                break
            if runner.tunnel and runner.tunnel.poll() is not None:
                step("!!", "cloudflared 进程已退出，公网地址失效")
                runner.tunnel = None
    except KeyboardInterrupt:
        on_signal(signal.SIGINT, None)
    finally:
        runner.stop(quiet=True)


if __name__ == "__main__":
    main()
