import hashlib
import ipaddress

from shortify.core.config import settings

_MOCK_COUNTRIES = ("US", "GB", "DE", "CA", "FR", "JP", "ZA", "AU")


def hash_ip(ip_address: str | None) -> str | None:
    """Return salted SHA-256 hex digest of an IP address."""
    if not ip_address:
        return None
    salted = f"{settings.secret_key}:{ip_address}".encode("utf-8")
    return hashlib.sha256(salted).hexdigest()


def lookup_country(ip_address: str | None) -> str | None:
    """Mock GeoIP lookup returning an ISO country code or LOCAL."""
    if not ip_address:
        return None
    try:
        ip_obj = ipaddress.ip_address(ip_address)
        if ip_obj.is_private or ip_obj.is_loopback:
            return "LOCAL"
    except ValueError:
        return "UNKNOWN"

    idx = sum(ord(ch) for ch in ip_address) % len(_MOCK_COUNTRIES)
    return _MOCK_COUNTRIES[idx]
