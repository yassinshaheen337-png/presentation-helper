from __future__ import annotations

from typing import Protocol

from app.integrations.ai.provider import ProviderRegistry


class _RegistryHolder:
    _instance: ProviderRegistry | None = None

    @classmethod
    def get(cls) -> ProviderRegistry:
        if cls._instance is None:
            cls._instance = ProviderRegistry()
        return cls._instance

    @classmethod
    def reset(cls) -> None:
        cls._instance = None


def ai_registry() -> ProviderRegistry:
    return _RegistryHolder.get()


def reset_ai_registry() -> None:
    _RegistryHolder.reset()


class _Unused(Protocol):
    pass
