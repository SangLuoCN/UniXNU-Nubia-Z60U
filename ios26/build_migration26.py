"""Build an isolated K80 post-install migration candidate on the internal build disk."""
import argparse
import json
import os
from pathlib import Path
import audit_trial26
import migration26
import test_migration26
import test_network_identity26
import test_timeout26
import timeout26
import trial26
from firmware26 import require


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parents[3])
    p.add_argument('--work',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();os.umask(0o077)
    base=a.workspace.resolve();work=a.work.resolve();out=a.output.resolve()
    external=(base/'Z60U-output').resolve()
    require(work.is_relative_to(base/'.local-build/nx26/r10-migration1'), 'Isolated internal build directory required')
    require(out.is_relative_to(base/'.local-build/nx26/r10-migration1') or out.is_relative_to(external), 'Unexpected candidate output directory')
    require(not out.exists(),'Fresh candidate output required')
    os.environ['PATH']=str(base/'.local-build/mtools-4.0.49')+os.pathsep+os.environ['PATH']
    test_migration26.test(base)
    test_timeout26.test(base/'references/UniXNU-zorn')
    test_network_identity26.main(base)
    if not (work/'progress/linked').exists():
        if (work/'progress').exists():
            import shutil
            require(set(p.name for p in (work/'progress').iterdir()) <= {'tc','pid1'}, 'Preserve partial build evidence')
            shutil.rmtree(work/'progress')
        timeout26.recompile(base,work,migration_resume=True)
    migration26.check_kernel(base,work/'progress')
    timeout26.check_kernel(base/'references/UniXNU-zorn',base/'.local-build/nx26',work/'progress')
    fw=base/'.local-build/nx26/r10/final'
    for name in ['core','uefi']:
        target=work/name
        if not target.exists():target.symlink_to(fw/name,target_is_directory=True)
        require(target.samefile(fw/name),'Unexpected firmware input')
    trial26.build(base,work,out,False,'R10',no_timeout=True,network_identity=True,migration_resume=True)
    receipt=audit_trial26.audit(base,work,out,'R10',no_timeout=True,network_identity=True,migration_resume=True)
    (out/'checks/independent-audit.json').write_text(json.dumps(receipt,indent=2)+chr(10))
    (out/'README.md').write_text('''# NX721J 23G90 数据迁移兼容引导候选

本轮日志确认 48 个系统应用已安装，SystemAppMigrator 已完成，后续 CoreLocationMigrator 等待且 Safari/SpringBoard 迁移插件报错。此候选按固定 K80 87a1a27 的 HFSX 成功启动方案，在下次 PID 1 启动前恢复同版本的完整迁移偏好，跳过剩余尚不受支持的硬件迁移。

仅接受 K80 23G90 Data 模板、含 23G90 构建标识的安装服务 MigrationInfo 和当前 NX721J 已安装的 48 项应用位图；首次安装或缺应用继续原流程。两个 plist 使用 K80 原始 138/295 字节；逐文件先写临时文件、设置 501:501/0600、fsync、rename、卷同步并读回。匹配现有内容不重复写。错误不冒充成功。

这是一项兼容启动配置，不表示剩余迁移任务或定位硬件已经实现。保留应用及现有 Data，不擦除分区；内核只更改迁移交接与单次诊断标识。UEFI、根卷、信任缓存、网络设备树属性和不限时看门狗策略沿用上一版。

已通过主机回归、原对象逐字节重编对照、arm64e 内核链接、完整启动包独立解包核验。尚未引导真机，不能确认已越过进度条或显示桌面。该镜像只供一次临时引导。
''')
    print('PASS migration resume candidate and independent audit',out,flush=True)

if __name__=='__main__':main()
