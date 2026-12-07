"""将桌面端生成的加密备份分块存入 Supabase。成功清单最后写入。"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx

from ibkr_engine.desktop_archive import ARCHIVE_MAGIC

BUCKET = "ibkr-private-backups"
CHUNK_SIZE = 8 * 1024 * 1024
MAX_CHUNKS = 4096
_TABLE = "/rest/v1/ibkr_backup_manifests"
_FIELDS = "id,profile_id,device_id,mode,masked_account,created_at,size,sha256,chunk_count"
_HASH = re.compile(r"[a-f0-9]{64}")


class CloudError(ValueError):
    """面向面板的错误，只保留可公开的状态。"""

    def __init__(self, message: str, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


def _uuid(value: Any) -> str:
    try:
        return str(UUID(str(value)))
    except ValueError:
        raise CloudError("云备份标识无效") from None


def _email(value: str) -> str:
    clean = value.strip()
    if len(clean) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+", clean):
        raise CloudError("请输入有效的邮箱")
    return clean


def _user_id(session: dict) -> str:
    user = session.get("user")
    if not isinstance(user, dict):
        raise CloudError("请重新登录云备份")
    return _uuid(user.get("id"))


def _account_fields(mode: str, masked_account: str) -> dict:
    if mode not in ("paper", "live"):
        raise CloudError("账户模式无效")
    if masked_account in ("", "***"):
        return {"mode": mode, "masked_account": ""}
    match = re.fullmatch(r"([A-Z]{1,2})[0-9]?[•…*]+([A-Z0-9]{2})", masked_account or "")
    if not match:
        raise CloudError("云备份只接受已隐藏的账户标识")
    return {"mode": mode, "masked_account": match[1] + "***" + match[2]}


def _session(body: dict) -> dict:
    _user_id(body)
    if not all(isinstance(body.get(k), str) and body[k] for k in ("access_token", "refresh_token")):
        raise CloudError("云服务返回的登录信息不完整")
    return {
        "access_token": body["access_token"],
        "refresh_token": body["refresh_token"],
        "expires_at": int(body.get("expires_at") or time.time() + int(body["expires_in"])),
        "user": {"id": _user_id(body), "email": body["user"].get("email", "")},
    }


def _manifest(row: dict) -> dict:
    try:
        size, count = int(row["size"]), int(row["chunk_count"])
        created = datetime.fromisoformat(row["created_at"])
        if not (
            0 < count <= MAX_CHUNKS and (count - 1) * CHUNK_SIZE < size <= count * CHUNK_SIZE
            and _HASH.fullmatch(row["sha256"]) and _HASH.fullmatch(row["profile_id"])
            and created.tzinfo is not None
        ):
            raise ValueError
        return {
            "id": _uuid(row["id"]), "profile_id": row["profile_id"],
            "device_id": _uuid(row["device_id"]), "date": created.astimezone(timezone.utc).date().isoformat(),
            "created_at": row["created_at"], "size": size, "sha256": row["sha256"],
            "chunk_count": count, **_account_fields(row.get("mode", "paper"), row.get("masked_account", "")),
        }
    except (TypeError, KeyError, ValueError):
        raise CloudError("云端备份清单无效") from None


def _part_key(owner: str, backup_id: str, index: int) -> str:
    return f"{owner}/{backup_id}/part-{index:05d}"


class CloudClient:
    def __init__(self, url: str, publishable_key: str, *, device_id: str | None = None,
                 transport: httpx.BaseTransport | None = None):
        url = url.strip().rstrip("/")
        if not re.fullmatch(r"https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.supabase\.co", url):
            raise CloudError("请输入 Supabase 托管项目的 HTTPS 地址")
        if not re.fullmatch(r"sb_publishable_[a-zA-Z0-9_-]+", publishable_key):
            raise CloudError("客户端只接受 Supabase 可公开密钥（sb_publishable_）")
        self.url = url
        self._key = publishable_key
        self._device = _uuid(device_id) if device_id else None
        self._transport = transport

    def _client(self, session: dict | None = None) -> httpx.Client:
        headers = {"apikey": self._key}
        if session is not None:
            _user_id(session)
            if not session.get("access_token"):
                raise CloudError("请重新登录云备份")
            headers["Authorization"] = "Bearer " + session["access_token"]
        return httpx.Client(base_url=self.url, headers=headers, transport=self._transport,
                            timeout=httpx.Timeout(60.0, connect=10.0), follow_redirects=False)

    @staticmethod
    def _request(client, method, path, **kwargs) -> httpx.Response:
        try:
            resp = client.request(method, path, **kwargs)
        except httpx.HTTPError:
            raise CloudError("云服务连接中断，请检查网络后重试") from None
        if not resp.is_success:
            reason = ""
            if path in {"/auth/v1/otp", "/auth/v1/verify"}:
                try:
                    detail = resp.json()
                    if isinstance(detail, dict):
                        reason = detail.get("error_code") or detail.get("code") or ""
                except ValueError:
                    pass
            if reason == "otp_expired":
                message = "验证码无效或已过期。请使用最近一封邮件中的验证码；首次邀请已过期时请联系管理员重发。"
            elif reason in ("otp_disabled", "signup_disabled"):
                message = "此邮箱尚未完成开通。首次登录请使用管理员邀请邮件中的验证码，或请管理员重新邀请。"
            elif reason == "email_address_not_authorized":
                message = "发信服务尚未允许向此邮箱发送邮件，请管理员检查 Supabase 的自定义 SMTP 设置。"
            elif path == "/auth/v1/otp" and resp.status_code >= 500:
                message = "云服务未能完成发码请求，请管理员在 Supabase 的 Auth 日志中核对发信记录和 SMTP 配置。"
            elif resp.status_code == 401:
                message = "云登录已失效，请重新登录"
            elif resp.status_code == 429:
                message = "云服务请求过于频繁，请稍后重试"
            else:
                message = f"云备份请求未成功（HTTP {resp.status_code}），请检查服务配置或稍后重试"
            raise CloudError(message, resp.status_code)
        return resp

    def request_code(self, email: str) -> None:
        with self._client() as c:
            self._request(c, "POST", "/auth/v1/otp", json={"email": _email(email), "create_user": False})

    def verify_code(self, email: str, code: str) -> dict:
        if not re.fullmatch(r"[0-9]{6,10}", code.strip()):
            raise CloudError("请输入邮件中的数字验证码")
        with self._client() as c:
            # Supabase 的 email 验证类型同时接受邀请确认码与后续邮箱登录码。
            result = self._request(c, "POST", "/auth/v1/verify", json={
                "type": "email", "email": _email(email), "token": code.strip(),
            })
        return _session(result.json())

    def refresh(self, session: dict) -> dict:
        if not session.get("refresh_token"):
            raise CloudError("请重新登录云备份")
        with self._client() as c:
            response = self._request(c, "POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                                     json={"refresh_token": session["refresh_token"]})
        new = _session(response.json())
        if _user_id(new) != _user_id(session):
            raise CloudError("刷新后的登录账户不一致")
        return new

    def _rows(self, c, owner, **filters):
        offset = 0
        while True:
            result = self._request(c, "GET", _TABLE, params={
                "select": _FIELDS, "owner_id": "eq." + owner, "order": "created_at.desc,id.desc",
                "limit": 100, "offset": offset, **filters,
            }).json()
            if not isinstance(result, list):
                raise CloudError("云服务返回的备份列表无效")
            yield from (_manifest(row) for row in result)
            if len(result) < 100:
                return
            offset += len(result)

    def list_backups(self, session: dict) -> list[dict]:
        with self._client(session) as c:
            return list(self._rows(c, _user_id(session), retired_at="is.null"))

    def _fetch_part(self, c, key):
        return self._request(c, "GET", f"/storage/v1/object/authenticated/{BUCKET}/{key}").content

    def _delete_parts(self, c, owner, backup_id, count):
        for start in range(0, count, 100):
            keys = [_part_key(owner, backup_id, i) for i in range(start, min(start + 100, count))]
            self._request(c, "DELETE", f"/storage/v1/object/{BUCKET}", json={"prefixes": keys})

    def _prune(self, c, owner, profile_id, device_id):
        self._request(c, "POST", "/rest/v1/rpc/ibkr_retire_backup_snapshots", json={
            "p_profile_id": profile_id, "p_device_id": device_id,
        })
        # 先取完整清单；边翻页边删除会漏过后面的记录。
        retired = list(self._rows(c, owner, profile_id="eq." + profile_id, device_id="eq." + device_id,
                                  retired_at="not.is.null"))
        for old in retired:
            self._delete_parts(c, owner, old["id"], old["chunk_count"])
            self._request(c, "DELETE", _TABLE, params={"id": "eq." + old["id"], "retired_at": "not.is.null"})

    def upload(self, session: dict, profile_id: str, archive: Path, *, device_id: str | None = None,
               mode: str = "paper", masked_account: str = "") -> dict:
        owner = _user_id(session)
        device = _uuid(device_id or self._device)
        account = _account_fields(mode, masked_account)
        if not _HASH.fullmatch(profile_id):
            raise CloudError("档案标识无效")
        backup_id = str(uuid4())
        digest = hashlib.sha256()
        count = size = attempted = 0
        with Path(archive).open("rb") as source, self._client(session) as c:
            if source.read(len(ARCHIVE_MAGIC)) != ARCHIVE_MAGIC:
                raise CloudError("只允许上传已加密的桌面备份")
            if os.fstat(source.fileno()).st_size > CHUNK_SIZE * MAX_CHUNKS:
                raise CloudError("备份超过单份容量上限")
            source.seek(0)
            try:
                while part := source.read(CHUNK_SIZE):
                    if count >= MAX_CHUNKS:
                        raise CloudError("备份超过单份容量上限")
                    key = _part_key(owner, backup_id, count)
                    attempted = count + 1
                    self._request(c, "POST", f"/storage/v1/object/{BUCKET}/{key}", content=part,
                                  headers={"Content-Type": "application/octet-stream", "x-upsert": "false"})
                    if self._fetch_part(c, key) != part:
                        raise CloudError("云端分块读回校验失败")
                    digest.update(part)
                    size += len(part)
                    count += 1
            except (CloudError, OSError):
                try:
                    self._delete_parts(c, owner, backup_id, attempted)
                except CloudError:
                    pass  # 没有成功清单，孤立分块由服务端定期回收。
                raise
            metadata = {"id": backup_id, "owner_id": owner, "profile_id": profile_id, "device_id": device, **account,
                        "size": size, "chunk_count": count, "sha256": digest.hexdigest()}
            # 服务端可能已提交但响应丢失，此后不得清空这些分块。
            try:
                self._request(c, "POST", _TABLE, json=metadata)
            except CloudError as exc:
                if exc.status_code is not None and 400 <= exc.status_code < 500 and exc.status_code != 409:
                    try:
                        self._delete_parts(c, owner, backup_id, count)
                    except CloudError:
                        pass
                    raise
            records = list(self._rows(c, owner, id="eq." + backup_id))
            if len(records) != 1 or any(records[0].get(k) != v for k, v in metadata.items() if k != "owner_id"):
                raise CloudError("未能确认云端成功清单，请稍后刷新备份列表")
            result = records[0]
            try:
                self._prune(c, owner, profile_id, device)
            except CloudError:
                result["cleanup_pending"] = True
            return result

    def download(self, session: dict, backup_id: str, destination: Path) -> None:
        owner = _user_id(session)
        backup_id = _uuid(backup_id)
        destination = Path(destination)
        with self._client(session) as c:
            rows = list(self._rows(c, owner, id="eq." + backup_id, retired_at="is.null"))
            if len(rows) != 1 or rows[0]["id"] != backup_id:
                raise CloudError("找不到此账户的可恢复备份")
            row = rows[0]
            digest = hashlib.sha256()
            tmp = tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".ibkr-download-", delete=False)
            try:
                with tmp:
                    for i in range(row["chunk_count"]):
                        part = self._fetch_part(c, _part_key(owner, backup_id, i))
                        if len(part) != min(CHUNK_SIZE, row["size"] - i * CHUNK_SIZE):
                            raise CloudError("下载的备份分块长度不符")
                        if i == 0 and not part.startswith(ARCHIVE_MAGIC):
                            raise CloudError("云端备份格式不符")
                        digest.update(part)
                        tmp.write(part)
                    tmp.flush()
                    os.fsync(tmp.fileno())
                if digest.hexdigest() != row["sha256"]:
                    raise CloudError("下载的备份完整性校验失败")
                os.replace(tmp.name, destination)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
