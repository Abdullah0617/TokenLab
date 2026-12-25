"""Offline evidence sizing with an optional preloaded tokenizer."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path


ENCODING_URL = "https://openaipublic.blob.core.windows.net/encodings/o200k_base.tiktoken"
ENCODING_SHA = "446a9538cb6c348e3516120d7c08b09f57c36495e2acfffe59a5bf8b0cfb1a2d"


def cache_dir():
    return Path(os.getenv("TOKENLAB_TOKENIZER_CACHE", ".tokenlab/tokenizer")).resolve()


@lru_cache(maxsize=1)
def encoder():
    directory = cache_dir()
    key = hashlib.sha1(ENCODING_URL.encode()).hexdigest()
    path = directory / key
    if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != ENCODING_SHA:
        return None
    try:
        import tiktoken
    except ImportError:
        return None
    os.environ["TIKTOKEN_CACHE_DIR"] = str(directory)
    return tiktoken.get_encoding("o200k_base")


def method():
    return "o200k_base" if encoder() else "ascii_byte_upper_bound"


def size(value: dict) -> int:
    text = json.dumps(value, separators=(",", ":"), ensure_ascii=True)
    codec = encoder()
    if codec:
        return len(codec.encode_ordinary(text))
    return len(text.encode("ascii"))


def main():
    import tiktoken
    directory = cache_dir()
    directory.mkdir(parents=True, exist_ok=True)
    os.environ["TIKTOKEN_CACHE_DIR"] = str(directory)
    tiktoken.get_encoding("o200k_base")
    print(f"Tokenizer cached at {directory}")


if __name__ == "__main__":
    main()
