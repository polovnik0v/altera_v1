import os
from typing import Optional

import httpx


class APIClient:
    def __init__(self, base_url: Optional[str] = None):
        self.base_url = base_url or os.getenv("BACKEND_URL", "http://backend:8000")
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=60)

    async def plan(self, payload: dict):
        resp = await self._client.post("/plan", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def period_plan(self, period: str, payload: dict):
        resp = await self._client.post(f"/plan/{period}", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def tasks(self, tg_id: str):
        resp = await self._client.get(f"/tasks/{tg_id}")
        resp.raise_for_status()
        return resp.json()

    async def add_task(self, payload: dict):
        resp = await self._client.post("/tasks", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def update_task_status(self, task_id: int, payload: dict):
        resp = await self._client.post(f"/tasks/{task_id}/status", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def retro(self, payload: dict):
        resp = await self._client.post("/retro", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def onboarding(self, payload: dict):
        resp = await self._client.post("/onboarding", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def onboarding_status(self, tg_id: str):
        resp = await self._client.get(f"/onboarding/status/{tg_id}")
        resp.raise_for_status()
        return resp.json()

    async def onboarding_parse(self, message: str):
        resp = await self._client.post("/onboarding/parse", json={"message": message})
        resp.raise_for_status()
        return resp.json()

    async def onboarding_save(self, payload: dict):
        resp = await self._client.post("/onboarding/save", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def plan_edit(self, payload: dict):
        resp = await self._client.post("/plan/edit", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def plan_upsert(self, payload: dict):
        resp = await self._client.post("/plan/upsert", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def onboarding_complete(self, payload: dict):
        resp = await self._client.post("/onboarding/complete", json=payload)
        resp.raise_for_status()
        return resp.json()

    async def onboarding_confirm(self, payload: dict):
        resp = await self._client.post("/onboarding/confirm", json=payload)
        resp.raise_for_status()
        return resp.json()


api_client = APIClient()
