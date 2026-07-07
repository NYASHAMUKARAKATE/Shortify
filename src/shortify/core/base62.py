import uuid

BASE62_ALPHABET = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
BASE62_BASE = len(BASE62_ALPHABET)


def generate_short_code() -> str:
    """Generate a random base62 short code based on a UUID."""
    # We use the integer value of a UUID4 to ensure randomness and avoid collisions
    num = uuid.uuid4().int
    # Take a smaller portion to keep the code short (e.g. 7-8 characters)
    # 62^7 is ~3.5 trillion possibilities
    num = num % (BASE62_BASE**7)
    return encode_base62(num)


def encode_base62(num: int) -> str:
    """Encode an integer to a Base62 string."""
    if num == 0:
        return BASE62_ALPHABET[0]

    arr = []
    base = BASE62_BASE
    while num:
        num, rem = divmod(num, base)
        arr.append(BASE62_ALPHABET[rem])
    arr.reverse()
    return "".join(arr)
