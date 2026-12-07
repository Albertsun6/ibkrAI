"""合天引擎命令行启动入口与 Uvicorn 异步主循环装配。"""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal

import uvicorn

from ibkr_engine.config import load_config
from ibkr_engine.logging_setup import setup_logging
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
    )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=(
            "合天：默认不报单。仅当 IBKR_ENGINE_TRADING_ENABLED 打开、"
            "本次确认已武装、且 Gateway 非只读时才 placeOrder"
        )
    )
    parser.add_argument("--config", default="", help="engine.yaml 路径")
    parser.add_argument("--data-dir", default="", help="数据目录")
    args = parser.parse_args(argv)

    cfg = load_config(
        args.config or None,
        data_dir=args.data_dir or None,
    )
    cfg.require_tokens()
    logger = setup_logging(cfg.log_dir, cfg.log_retain_days)
    logger.info(
        "启动 account_mode=%s (%s) host=%s port=%s terminal=%s",
        cfg.account_mode,
        cfg.account_mode_zh,
        cfg.ib_host,
        cfg.ib_port,
        cfg.ib_terminal,
    )
    engine = Engine.from_config(cfg)
    engine.start()
    app = create_app(engine)

    async def runner() -> None:
        config = build_uvicorn_config(app, cfg.panel_host, cfg.panel_port)
        server = uvicorn.Server(config)

        async def ticks() -> None:
            hub = getattr(app.state, "hub", None)
            ws_hub = getattr(app.state, "ws_hub", None)
            while not engine._stop and not server.should_exit:
                try:
                    await asyncio.to_thread(engine.tick)
                    if hub is not None:
                        await asyncio.to_thread(hub.publish_if_changed)
                        await asyncio.to_thread(hub.publish_detail_if_changed)
                    if ws_hub is not None:
                        ws_hub.notify_dirty()
                except Exception:
                    logging.getLogger("ibkr_engine").exception("tick 失败")
                await asyncio.sleep(cfg.tick_sec)

        task = asyncio.create_task(ticks())
        try:
            await server.serve()
        finally:
            engine.stop()
            task.cancel()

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


if __name__ == "__main__":
    main()
