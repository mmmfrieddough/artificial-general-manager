import pytest


@pytest.fixture
def anyio_backend() -> str:
    # asyncio only: the adapter's semaphore and lock are asyncio primitives, so
    # parametrizing this over trio the way anyio's docs suggest fails on the
    # first request.
    return "asyncio"
