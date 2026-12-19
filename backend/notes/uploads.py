"""Validação de upload de imagem: magic bytes, tamanho, limite de pixels e reencode (remove EXIF/metadados)."""
from __future__ import annotations

import io
import uuid

from PIL import Image, ImageOps, UnidentifiedImageError

_ASSINATURAS = {b"\xff\xd8\xff": "jpeg", b"\x89PNG\r\n\x1a\n": "png"}


class UploadInvalido(ValueError):
    pass


def _tipo_por_assinatura(b: bytes) -> str | None:
    for sig, tipo in _ASSINATURAS.items():
        if b.startswith(sig):
            return tipo
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    return None


def validar_e_normalizar(dados: bytes, max_bytes: int, max_pixels: int) -> tuple[bytes, str]:
    """Devolve (bytes JPEG reencodados, nome de arquivo aleatório). Ignora nome/Content-Type enviados pelo cliente."""
    if not dados:
        raise UploadInvalido("arquivo vazio")
    if len(dados) > max_bytes:
        raise UploadInvalido("arquivo acima do limite de tamanho")
    if _tipo_por_assinatura(dados) is None:
        raise UploadInvalido("formato não permitido (use JPEG, PNG ou WEBP)")
    Image.MAX_IMAGE_PIXELS = max_pixels            # Pillow lança DecompressionBombError acima de 2x
    try:
        with Image.open(io.BytesIO(dados)) as im:
            im.verify()
        with Image.open(io.BytesIO(dados)) as im:
            if im.width * im.height > max_pixels:
                raise UploadInvalido("imagem com pixels demais")
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1280, 1280))
            saida = io.BytesIO()
            im.save(saida, format="JPEG", quality=88)   # reencode: descarta EXIF/GPS e dados anexados
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as e:
        raise UploadInvalido("imagem inválida ou corrompida") from e
    return saida.getvalue(), f"{uuid.uuid4().hex}.jpg"
