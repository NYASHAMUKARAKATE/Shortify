"""Locust load test simulating Shortify redirect, link, and analytics traffic."""

import random
import string
import uuid

from locust import HttpUser, between, task


def _random_alias(length: int = 8) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(random.choices(alphabet, k=length))


class ShortifyUser(HttpUser):  # type: ignore[misc]
    """Simulated user creating links, hitting redirects, and reading stats."""

    wait_time = between(0.1, 0.5)

    def on_start(self) -> None:
        email = f"load_{uuid.uuid4().hex[:10]}@example.com"
        password = "loadtest-password-123"
        self.client.post(
            "/api/v1/users/register",
            json={"email": email, "password": password},
        )
        res = self.client.post(
            "/api/v1/users/login",
            data={"username": email, "password": password},
        )
        self.headers: dict[str, str] = {}
        self.links: list[tuple[str, str]] = []
        if res.status_code == 200:
            token = res.json()["access_token"]
            self.headers = {"Authorization": f"Bearer {token}"}
            self._create_link()

    def _create_link(self) -> None:
        if not self.headers:
            return
        alias = _random_alias()
        res = self.client.post(
            "/api/v1/links",
            json={
                "original_url": f"https://example.com/{alias}",
                "short_code": alias,
            },
            headers=self.headers,
            name="POST /api/v1/links",
        )
        if res.status_code == 201:
            data = res.json()
            self.links.append((data["id"], data["short_code"]))

    @task(8)  # type: ignore[misc]
    def redirect(self) -> None:
        if not self.links:
            return
        _, short_code = random.choice(self.links)
        self.client.get(
            f"/{short_code}",
            allow_redirects=False,
            name="GET /{short_code}",
        )

    @task(1)  # type: ignore[misc]
    def create_link(self) -> None:
        self._create_link()

    @task(1)  # type: ignore[misc]
    def read_stats(self) -> None:
        if not self.links or not self.headers:
            return
        url_id, _ = random.choice(self.links)
        self.client.get(
            f"/api/v1/links/{url_id}/stats?group_by=country",
            headers=self.headers,
            name="GET /api/v1/links/{id}/stats",
        )
