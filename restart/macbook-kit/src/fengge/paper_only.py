"""只连 IBKR 模拟账户（paper）的硬性规则。

这些常量写死在代码里，不从 config/default.yaml、data/settings.json 或网页读取，
任何配置都不能覆盖。改这里等于改安全边界，必须经峰哥和 Eva 同意。
"""

from __future__ import annotations

from typing import Iterable

# IB Gateway 模拟账户默认端口。只认这一个。
PAPER_PORT = 4002
# 只允许连本机 IB Gateway。
PAPER_HOST = "127.0.0.1"
# IBKR 模拟账户号以 DU 开头。
PAPER_ACCOUNT_PREFIX = "DU"
# 峰哥的真实账户，永远拒绝。
# 入库版本已脱敏：真实账户号不进 Git，这里是占位符 U00000000。任何不是 DU 开头的账户
# 本来就会被 is_paper_account 拒绝，本集合只是第二道保险；部署到峰哥电脑时按需在本机副本里换回。
FORBIDDEN_ACCOUNTS = frozenset({"U00000000"})
# 其他已知的非模拟端口（Gateway 实盘 4001、TWS 实盘 7496、TWS 模拟 7497）。
KNOWN_NON_PAPER_GATEWAY_PORTS = frozenset({4001, 7496, 7497})


class PaperOnlyViolation(RuntimeError):
    """发现可能连到非模拟账户时抛出。调用方必须停下、断开并报警。"""


def check_port(port: int | str | None) -> int:
    try:
        value = int(port)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise PaperOnlyViolation(f"端口无效：{port!r}，只允许 {PAPER_PORT}") from exc
    if value != PAPER_PORT:
        raise PaperOnlyViolation(f"端口 {value} 不是模拟账户端口 {PAPER_PORT}，拒绝连接")
    return value


def check_host(host: str | None) -> str:
    if (host or "").strip() not in {PAPER_HOST, "localhost"}:
        raise PaperOnlyViolation(f"只允许连本机 IB Gateway，拒绝 {host!r}")
    return PAPER_HOST


def is_paper_account(account: str | None) -> bool:
    acct = (account or "").strip().upper()
    if not acct:
        return False
    if acct in FORBIDDEN_ACCOUNTS:
        return False
    return acct.startswith(PAPER_ACCOUNT_PREFIX)


def mask_account(account: str | None) -> str:
    acct = (account or "").strip()
    if len(acct) <= 4:
        return "***"
    return acct[:2] + "***" + acct[-2:]


def check_accounts(accounts: Iterable[str] | None) -> str:
    """连上 IB Gateway 后调用。所有账户都必须是 DU 开头且不是真实账户。

    返回唯一的模拟账户号；没有账户、多于一个账户或任何一个不合格都拒绝。
    """
    accts = [str(a).strip().upper() for a in (accounts or []) if str(a).strip()]
    if not accts:
        raise PaperOnlyViolation("IB Gateway 没有返回任何账户，无法确认是模拟账户，拒绝继续")
    bad = [a for a in accts if not is_paper_account(a)]
    if bad:
        shown = ", ".join(mask_account(a) for a in bad)
        raise PaperOnlyViolation(f"发现非模拟账户（{shown}），已断开。只允许 DU 开头的模拟账户")
    if len(set(accts)) != 1:
        raise PaperOnlyViolation("IB Gateway 返回了多个账户，无法确认下单去向，拒绝继续")
    return accts[0]


def check_order_account(account: str | None, expected: str | None) -> str:
    """每次下单前调用：账户必须仍是模拟账户，并且和连接时确认的一致。"""
    if not is_paper_account(account):
        raise PaperOnlyViolation(f"下单账户 {mask_account(account)} 不是模拟账户，拒绝下单")
    if expected and (account or "").strip().upper() != expected.strip().upper():
        raise PaperOnlyViolation("下单账户和连接时确认的模拟账户不一致，拒绝下单")
    return (account or "").strip().upper()
