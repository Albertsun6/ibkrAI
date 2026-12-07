"""桌面版的独立钥匙串条目。密钥通过 Security.framework 传递。"""

from __future__ import annotations

import ctypes as c
import uuid


class Keychain:
    def __init__(self, device_id: str):
        self.account = str(uuid.UUID(device_id)).encode()
        self.security = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
        self.core = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
        self.core.CFRelease.argtypes = [c.c_void_p]
        self.core.CFRelease.restype = None
        self._cache: dict[str, str] = {}

    def _item(self, name: str):
        service = ("ibkrAI.desktop." + name).encode()
        size, buf, item = c.c_uint32(), c.c_void_p(), c.c_void_p()
        rc = self.security.SecKeychainFindGenericPassword(
            None, len(service), service, len(self.account), self.account,
            c.byref(size), c.byref(buf), c.byref(item),
        )
        if rc == -25300:
            return service, None, ""
        if rc:
            raise ValueError(f"无法读取登录钥匙串，请检查 macOS 授权（{rc}）")
        try:
            value = c.string_at(buf, size.value).decode()
        finally:
            self.security.SecKeychainItemFreeContent(None, buf)
        return service, item, value

    def get(self, name: str) -> str:
        if name not in self._cache:
            _, item, value = self._item(name)
            if item:
                self.core.CFRelease(item)
            self._cache[name] = value
        return self._cache[name]

    def set(self, name: str, value: str) -> None:
        service, item, _ = self._item(name)
        encoded = value.encode()
        if item:
            try:
                if encoded:
                    rc = self.security.SecKeychainItemModifyAttributesAndData(item, None, len(encoded), encoded)
                else:
                    rc = self.security.SecKeychainItemDelete(item)
            finally:
                self.core.CFRelease(item)
        elif encoded:
            rc = self.security.SecKeychainAddGenericPassword(
                None, len(service), service, len(self.account), self.account, len(encoded), encoded, None,
            )
        else:
            rc = 0
        if rc:
            raise ValueError(f"无法保存到登录钥匙串，请检查 macOS 授权（{rc}）")
        self._cache[name] = value
