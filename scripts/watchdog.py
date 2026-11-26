# -*- coding: utf-8 -*-
"""看门狗：父进程（启动器）退出后，强制结束其子进程。

为什么要独立进程：
- 启动窗口被直接关闭时，Python 来不及执行清理代码；
- Windows Job Object 在「已被别的 Job 包裹」的环境里无法二次绑定；
- 于是用一个脱离控制台的独立进程等待父进程句柄，父进程一消失就 taskkill 子进程，
  确保 Flask 与 cloudflared 一定被回收，公网地址不会残留。

用法（由 launcher.py 调用，勿手动执行）：
    python scripts/watchdog.py <父进程PID> <子进程PID> [更多子进程PID...]
"""
import ctypes
import subprocess
import sys

SYNCHRONIZE = 0x00100000
INFINITE = 0xFFFFFFFF


def main():
    if len(sys.argv) < 2:
        return
    try:
        ppid = int(sys.argv[1])
    except ValueError:
        return
    children = [int(x) for x in sys.argv[2:] if x.isdigit()]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    kernel32.WaitForSingleObject.restype = ctypes.c_ulong

    handle = kernel32.OpenProcess(SYNCHRONIZE, False, ppid)
    if not handle:
        return
    # 阻塞直到父进程结束
    kernel32.WaitForSingleObject(handle, INFINITE)

    for pid in children:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
        except Exception:
            pass


if __name__ == "__main__":
    main()
