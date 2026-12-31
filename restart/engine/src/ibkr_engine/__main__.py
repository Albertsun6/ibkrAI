"""合天引擎命令行启动入口与 Uvicorn 异步主循环装配。"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import os
import signal
import sys

import uvicorn

from ibkr_engine.account_ledger import ledger_dir
from ibkr_engine.auto_updater import set_upgrade_draining
from ibkr_engine.backup import engine_runtime_lock
from ibkr_engine.config import load_config, resolve_data_dir
from ibkr_engine.logging_setup import setup_logging
from ibkr_engine.packaged import RESTART_CODE, active as is_packaged
from ibkr_engine.packaged.updater import make_updater
from ibkr_engine.personal import prepare_personal_dir, user_dir
from ibkr_engine.runtime import Engine
from ibkr_engine.web.app import create_app


def build_uvicorn_config(app, host: str, port: int) -> uvicorn.Config:
    """tailscale serve 会带 X-Forwarded-For。若信任 127.0.0.1 为代理，
    request.client 会被改成访客 tailnet IP，loopback 检查会误杀。
    必须关掉 proxy_headers。部署里的 FORWARDED_ALLOW_IPS=192.0.2.1 可删。
    """
    return uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
        access_log=False,
        proxy_headers=False,
        ws_max_size=262144,
        ws_max_queue=64,
        timeout_graceful_shutdown=3,
    )


def main(argv: list[str] | None = None) -> None:
    raw_argv = list(argv) if argv is not None else list(sys.argv[1:])
    parser = argparse.ArgumentParser(
        description=(
            "合天：每一笔都要本人确认才会下单，Gateway 勾着 Read-Only API 时下不了。"
            "IBKR_ENGINE_TRADING_ENABLED 写了就以它为准；没写时，新安装默认能下单，老安装默认不报单"
        )
    )
    parser.add_argument("--config", default="", help="engine.yaml 路径")
    parser.add_argument("--data-dir", default="", help="数据目录")
    args = parser.parse_args(raw_argv)

    # 接管旧设置必须早于读配置。它失败时不能拿默认值顶上，所以升级回滚守卫还要排在它前面。
    data_dir = resolve_data_dir(args.data_dir or None)
    updater = make_updater(data_dir)
    if updater.reconcile_startup_upgrade_before_serve():
        logging.getLogger("ibkr_engine").warning("冷启动崩溃守卫已回滚至旧版本，立即原地重启")
        set_upgrade_draining(False)
        os.execv(sys.executable, [sys.executable, "-m", "ibkr_engine", *raw_argv])
    with engine_runtime_lock(data_dir):
        personal_state = prepare_personal_dir(data_dir)

    cfg = load_config(
        args.config or None,
        data_dir=data_dir,
    )
    if (ledger := ledger_dir(data_dir, cfg)) != data_dir:
        cfg = load_config(args.config or None, data_dir=ledger)
    cfg.require_tokens()
    logger = setup_logging(cfg.log_dir, cfg.log_retain_days)
    logger.info("个人目录 %s（%s）", user_dir(cfg.data_dir), personal_state)
    logger.info(
        "启动 account_mode=%s (%s) host=%s port=%s terminal=%s",
        cfg.account_mode,
        cfg.account_mode_zh,
        cfg.ib_host,
        cfg.ib_port,
        cfg.ib_terminal,
    )
    restart_requested = False
    with engine_runtime_lock(cfg.data_dir):
        engine = Engine.from_config(cfg)
        engine.auto_updater = updater
        engine.start()
        app = create_app(engine)

        async def runner() -> None:
            nonlocal restart_requested
            config = build_uvicorn_config(app, cfg.panel_host, cfg.panel_port)
            server = uvicorn.Server(config)

            def _trigger_restart() -> None:
                nonlocal restart_requested
                restart_requested = True
                engine._stop = True
                server.should_exit = True

            updater.bind_restart_callback(_trigger_restart)

            async def ticks() -> None:
                hub = getattr(app.state, "hub", None)
                ws_hub = getattr(app.state, "ws_hub", None)
                startup_confirmed = False
                while not engine._stop and not server.should_exit:
                    try:
                        await asyncio.to_thread(engine.tick)
                        with contextlib.suppress(Exception):  # 写不出去不能连累这一轮
                            await asyncio.to_thread(updater.report_busy, engine)
                        if not startup_confirmed and engine.desk_healthy():
                            startup_confirmed = True
                            updater.confirm_startup_upgrade_healthy()
                            if updater.settings().get("auto_upgrade_on_startup"):
                                asyncio.create_task(
                                    asyncio.to_thread(
                                        updater.apply_upgrade,
                                        engine,
                                        trigger="startup",
                                        actor="startup",
                                    )
                                )
                        if hub is not None:
                            await asyncio.to_thread(hub.publish_if_changed)
                            await asyncio.to_thread(hub.publish_detail_if_changed)
                        if ws_hub is not None:
                            ws_hub.notify_dirty()
                    except Exception:
                        logging.getLogger("ibkr_engine").exception("tick 失败")
                    await asyncio.sleep(cfg.tick_sec)

            def _hangup() -> None:
                logger.warning("开着合天的终端窗口关了，合天跟着退出")
                server.should_exit = True

            if signal.getsignal(signal.SIGHUP) == signal.SIG_DFL:  # 用 nohup 起的不管
                asyncio.get_running_loop().add_signal_handler(signal.SIGHUP, _hangup)
            task = asyncio.create_task(ticks())
            try:
                await server.serve()
            finally:
                got = [signal.Signals(s).name for s in getattr(server, "_captured_signals", [])]
                logger.warning("网页后台停下：%s", "准备重启" if restart_requested else f"收到 {'、'.join(got)}" if got else "正常退出")
                engine.stop()
                task.cancel()
                try:
                    await asyncio.wait_for(task, timeout=2.0)
                except (asyncio.CancelledError, asyncio.TimeoutError, Exception):
                    pass

        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, engine.stop)
            except NotImplementedError:
                pass
        try:
            loop.run_until_complete(runner())
        finally:
            loop.close()

    if restart_requested and is_packaged():
        raise SystemExit(RESTART_CODE)  # 由 packaged/boot.py 接着做升级、恢复或重新启动
    if restart_requested:
        logger.info("平滑升级重启：os.execv 切换新版本进程")
        set_upgrade_draining(False)
        os.execv(sys.executable, [sys.executable, "-m", "ibkr_engine", *raw_argv])


if __name__ == "__main__":
    main()
