"""面板只认自己的地址，挡住别人的域名。"""

from __future__ import annotations

from ipaddress import ip_address
from urllib.parse import urlsplit


def foreign_host(cfg, host: str) -> bool:
    """别人的域名也能解析到 127.0.0.1（DNS 重绑定），浏览器会当成同源，令牌和来源校验都拦不住，只能看 Host。

    放行的都是外人注册不到的：IP、不带点的机器名、*.localhost、*.ts.net，以及配置里写明的面板地址。
    """
    try:
        name = (urlsplit(f"//{host}").hostname or "").rstrip(".")
    except ValueError:
        return True
    if not name:
        return bool(host)
    try:
        ip_address(name)
        return False
    except ValueError:
        pass
    own = urlsplit(cfg.panel_public_url or "").hostname
    return "." in name and not name.endswith((".localhost", ".ts.net")) and name != own
