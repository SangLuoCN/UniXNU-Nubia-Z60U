"""Build and audit an R10 derivative with no session expiry. Host only."""

import argparse
import json
import os
from pathlib import Path

import audit_trial26
import test_timeout26
import timeout26
import trial26
from firmware26 import require


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--network-identity", action="store_true",
                        help="Use K80 MobileGestalt handoff with NX721J development MACs")
    args = parser.parse_args()
    os.umask(0o077)
    base, work, output = args.workspace.resolve(), args.work.resolve(), args.output.resolve()
    mtools = base / ".local-build/mtools-4.0.49"
    if (mtools / "mformat").is_file():
        os.environ["PATH"] = str(mtools) + os.pathsep + os.environ["PATH"]
    require(not output.exists(), "Use a fresh image output")
    test_timeout26.test(base / "references/UniXNU-zorn")
    if args.network_identity:
        import test_network_identity26

        test_network_identity26.main(base)
    if not (work / "progress").exists():
        timeout26.recompile(base, work)
    else:
        timeout26.check_kernel(base / "references/UniXNU-zorn", base / ".local-build/nx26", work / "progress")
    firmware = base / ".local-build/nx26/r10/final"
    for name in ("core", "uefi"):
        target = work / name
        if not target.exists():
            target.symlink_to(firmware / name, target_is_directory=True)
        require(target.samefile(firmware / name), "Unexpected firmware tree")
    trial26.build(base, work, output, False, "R10", no_timeout=True, network_identity=args.network_identity)
    audit = audit_trial26.audit(base, work, output, "R10", no_timeout=True, network_identity=args.network_identity)
    (output / "checks/independent-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    (output / "README.md").write_text(
        "# NX721J iOS 26.6.2 不限时开发引导镜像\n\n"
        "已取消 300 秒会话到期复位，启动参数为 `zorn26_trial_seconds=0`。\n"
        "仅已安装的独立系统模式允许不限时；原有根卷身份验证继续执行。\n"
        "硬件看门狗每 10 秒喂狗，45 秒 bark / 55 秒 bite、喂狗失败复位、panic 复位保持。\n"
        "终端 panic 最长显示 8 秒；成功运行没有自动到期复位。\n\n"
        "已通过真实策略源码的模拟时钟测试：有期限模式在 300 秒复位，"
        "不限时模式到 600 秒不复位，喂狗错误仍触发复位。此测试不是手机运行验证。\n"
        "内核从源码重新编译相应平台对象并链接，UEFI、根卷、Data 和缓存开发开关沿用 R10。\n"
        "现有 R10 日志区非空时，日志写入器仍会停止，不覆盖旧日志。\n\n"
        "此镜像尚未发送给手机或执行引导。每个镜像仍只供一次引导使用。\n"
        "取消到期复位不代表已解决桌面未出现的问题。\n"
    )
    if args.network_identity:
        with (output / "README.md").open("a") as note:
            note.write("\n已按 K80 参考项目补充 /chosen 的 Wi-Fi、蓝牙、以太网开发地址，"
                       "用于消除 MobileGestalt 的网络服务匹配等待。地址均为独立的本地管理单播地址，"
                       "不表示手机出厂 MAC 或射频已适配。此修复只改设备树交接；"
                       "内核、固件、根卷和 Data 使用上一版输入，尚待真机比较超时次数及迁移完成时间。\n")
    print("PASS no-session-timeout boot image and independent audit:", output, flush=True)


if __name__ == "__main__":
    main()
