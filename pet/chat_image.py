"""Prepare a bounded, metadata-free image for the current chat request."""
from base64 import b64encode
from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps


MAX_IMAGE_EDGE = 2048
MAX_IMAGE_FILE = 16 * 1024 * 1024
MAX_IMAGE_PIXELS = 24_000_000
MAX_UPLOAD = 2 * 1024 * 1024
IMAGE_FORMATS = ("PNG", "JPEG", "WEBP")


@dataclass(frozen=True)
class ChatImage:
    data: bytes
    mime: str

    @classmethod
    def from_file(cls, path):
        try:
            with open(path, "rb") as handle:
                data = handle.read(MAX_IMAGE_FILE + 1)
        except OSError:
            raise ValueError("无法读取选中的图片。") from None
        return cls.from_bytes(data)

    @classmethod
    def from_bytes(cls, data):
        if len(data) > MAX_IMAGE_FILE:
            raise ValueError("请选择不超过 16 MB 的图片。")
        try:
            source = Image.open(BytesIO(data), formats=IMAGE_FORMATS)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
            raise ValueError("无法读取图片，请选择 PNG、JPEG 或 WebP。") from None
        with source:
            if source.width * source.height > MAX_IMAGE_PIXELS:
                raise ValueError("图片尺寸过大，请先裁剪或缩小。")
            if getattr(source, "is_animated", False):
                raise ValueError("请选择静态图片，或先截取动画中的一帧。")
            try:
                image = ImageOps.exif_transpose(source).convert(
                    "RGBA" if "A" in source.getbands() or "transparency" in source.info else "RGB")
            except (OSError, ValueError, SyntaxError):
                raise ValueError("图片内容损坏，无法预览。") from None
        image.thumbnail((MAX_IMAGE_EDGE, MAX_IMAGE_EDGE), Image.Resampling.LANCZOS)
        image.info.clear()
        encoded = BytesIO()
        image.save(encoded, "PNG")
        if encoded.tell() <= MAX_UPLOAD:
            return cls(encoded.getvalue(), "image/png")

        if image.mode == "RGBA":
            background = Image.new("RGB", image.size, "white")
            background.paste(image, mask=image.getchannel("A"))
            image = background
        encoded = BytesIO()
        image.save(encoded, "JPEG", quality=88)
        if encoded.tell() > MAX_UPLOAD:
            raise ValueError("图片内容过大，请先裁剪或缩小。")
        return cls(encoded.getvalue(), "image/jpeg")

    def content_part(self):
        data = b64encode(self.data).decode("ascii")
        return {"type": "image_url", "image_url": {"url": f"data:{self.mime};base64,{data}"}}


def vision_probe():
    """Build a small test image without reading any user content."""
    encoded = BytesIO()
    Image.new("RGB", (144, 144), "#2060ec").save(encoded, "PNG")
    return ChatImage(encoded.getvalue(), "image/png")
