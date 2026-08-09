"""
图片哈希修改 — 规避平台图片查重

原理: 对图片施加人眼无法察觉的修改，使 MD5/SHA/phash 完全不同

方法:
  1. 裁剪 1px 边缘（改变边缘像素）
  2. 添加极低噪点（每像素 1/255 随机值）
  3. 微调亮度/对比度（±2%）
  4. 删除 EXIF 元数据
  5. 以不同质量参数重编码
"""

import io
import logging
import random
from pathlib import Path
from typing import Optional

from PIL import Image, ImageFilter, ImageEnhance

logger = logging.getLogger(__name__)


class ImageObfuscator:
    """
    图片去重处理器

    用法:
      obf = ImageObfuscator()
      new_path = obf.process("input.jpg")
      new_bytes = obf.process_bytes(image_bytes)
    """

    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = output_dir or Path("data/processed/obfuscated")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def process(self, input_path: Path, output_path: Optional[Path] = None) -> Path:
        """
        对单张图片执行所有混淆操作，输出新文件

        Args:
            input_path: 输入图片路径
            output_path: 输出路径（默认自动生成）

        Returns:
            输出文件路径
        """
        img = Image.open(input_path).convert("RGB")
        output_path = output_path or (self.output_dir / f"obf_{input_path.name}")

        img = self._crop_1px(img)
        img = self._add_noise(img)
        img = self._tweak_brightness(img)
        img = self._strip_metadata(img)

        # 以随机质量重编码（JPEG 80-95）
        quality = random.randint(80, 95)
        img.save(output_path, "JPEG", quality=quality, optimize=True)

        logger.debug(f"图片混淆完成: {input_path.name} → {output_path.name}")
        return output_path

    def process_bytes(self, image_bytes: bytes) -> bytes:
        """
        处理内存中的图片字节

        Args:
            image_bytes: 原始图片字节

        Returns:
            混淆后的图片字节
        """
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        img = self._crop_1px(img)
        img = self._add_noise(img)
        img = self._tweak_brightness(img)
        img = self._strip_metadata(img)

        buf = io.BytesIO()
        quality = random.randint(80, 95)
        img.save(buf, "JPEG", quality=quality, optimize=True)
        return buf.getvalue()

    # ---- 具体操作 ----

    @staticmethod
    def _crop_1px(img: Image.Image) -> Image.Image:
        """裁剪 1px 边缘（改变边缘哈希）"""
        w, h = img.size
        if w > 2 and h > 2:
            return img.crop((1, 1, w - 1, h - 1))
        return img

    @staticmethod
    def _add_noise(img: Image.Image) -> Image.Image:
        """添加极低噪点（人眼不可见，哈希完全不同）"""
        pixels = img.load()
        w, h = img.size
        # 随机修改 0.5% 的像素，每通道 ±3
        for _ in range(int(w * h * 0.005)):
            x = random.randint(0, w - 1)
            y = random.randint(0, h - 1)
            r, g, b = pixels[x, y]
            pixels[x, y] = (
                max(0, min(255, r + random.randint(-3, 3))),
                max(0, min(255, g + random.randint(-3, 3))),
                max(0, min(255, b + random.randint(-3, 3))),
            )
        return img

    @staticmethod
    def _tweak_brightness(img: Image.Image) -> Image.Image:
        """微调亮度 ±3%"""
        factor = 1.0 + random.uniform(-0.03, 0.03)
        return ImageEnhance.Brightness(img).enhance(factor)

    @staticmethod
    def _strip_metadata(img: Image.Image) -> Image.Image:
        """删除所有 EXIF/元数据"""
        # 保存为纯像素数据再重新打开即可剥离元数据
        data = list(img.getdata())
        new_img = Image.new(img.mode, img.size)
        new_img.putdata(data)
        return new_img
