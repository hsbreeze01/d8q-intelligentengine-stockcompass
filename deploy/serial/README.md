# 共享日线批处理串行模式

仅适用于 47 上 Stock2、突破回踩的两个 daily.service。保留原 timer 和市场批次依赖。两组任务先到先运行，Stock2 通常在 22:00 启动，突破回踩通常在 22:15 启动。单机锁 /run/d8q-strategy-daily.lock 覆盖计算、权限和分发。基础服务的 ExecStartPost 已移入 daily.sh，在锁内执行，更新原单元时须核对脚本中的分发命令。保留原用户、环境文件、工作目录和独立结果。

只在两个任务均空闲时操作。先把 daily.sh 以 root 所有、0644 安装到 /etc/d8q/serial/daily.sh，将本目录中两个 *.service.d/70-serial.conf 按原相对路径安装到 /etc/systemd/system。运行 systemctl daemon-reload 和 systemd-analyze verify d8q-stock2-daily.service d8q-breakout-daily.service，核对两项 ExecStart 均为 flock、ExecStartPost 为空。不重启计时器，不手工重跑批次。

最长等锁 1200 秒，超时返回 75，不绕过锁。超时不终止持锁方。journalctl 查看等待秒数及 compute、deliver、done。失败后先核对 111 对应日期文件和批次完整性，再决定是否补跑。该锁不覆盖跨主机传输后的入库、盘中任务或按需查询。

回退时等待两项空闲，只移走本目录对应的两个 70-serial.conf，daemon-reload 后原命令和分发自动恢复。不要删除运行中的锁文件。恢复并行前，建议在副本上验证并发输出与串行一致、共享行情完整、内存及磁盘有余量、分发早于 22:45 同步，再人工切换。
